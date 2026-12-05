"""Authenticated course-site companion for copies of new accepted replay POSTs."""

import hashlib
import hmac
import http.client
import ipaddress
import json
import os
import re
import socket
import sqlite3
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

ROOT = Path(__file__).parent
SOURCE = Path(os.getenv("RELAY_SOURCE", "/course-evidence/agent.sqlite3"))
STATE = Path(os.getenv("RELAY_STATE", "/evidence/relay.sqlite3"))
ACCESS_KEY = Path(os.getenv("RELAY_ACCESS_KEY", "/run/nvda-destination-key"))
PATHS = {"prediction": "/v1/predictions", "evidence": "/v1/agent-events"}


def destination(url):
    if len(url) > 512 or any(ord(c) <= 32 or ord(c) >= 127 for c in url):
        raise ValueError("Enter a public HTTPS base URL.")
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment or not re.fullmatch(r"[A-Za-z0-9.\-]+", parsed.hostname)
            or not re.fullmatch(r"(?:/[A-Za-z0-9._~/-]*)?", parsed.path)
            or any(part in (".", "..") for part in parsed.path.split("/"))):
        raise ValueError("Enter a public HTTPS base URL without credentials, a query, or a fragment.")
    port = parsed.port or 443
    addresses = tuple(dict.fromkeys(info[4][0] for info in socket.getaddrinfo(
        parsed.hostname, port, type=socket.SOCK_STREAM)))
    if not addresses or any(not ipaddress.ip_address(a).is_global or ipaddress.ip_address(a).is_multicast for a in addresses):
        raise ValueError("The host must resolve to public addresses reachable from EC2.")
    return parsed, port, addresses


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, port, address):
        super().__init__(host, port, timeout=4)
        # Connect to the checked address while TLS still verifies the original hostname.
        self._create_connection = lambda _host_port, timeout, source: socket.create_connection(
            (address, port), timeout, source)


def deliver(url, kind, payload, key):
    parsed, port, addresses = destination(url)
    for address in addresses[:3]:
        with closing(PinnedHTTPSConnection(parsed.hostname, port, address)) as connection:
            try:
                connection.request("POST", parsed.path.rstrip("/") + PATHS[kind], body=payload.encode("utf-8"),
                                   headers={"Content-Type": "application/json", "Idempotency-Key": key})
                status = connection.getresponse().status
            except OSError:
                continue
            if 200 <= status < 300:
                return True, f"Delivered (HTTP {status})"
            return False, f"Destination returned HTTP {status}"
    return False, "Could not connect to destination"


def state():
    return closing(sqlite3.connect(STATE))


def source():
    return closing(sqlite3.connect(SOURCE.as_uri() + "?mode=ro", uri=True))


def initialize():
    with state() as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS target (
                id INTEGER PRIMARY KEY CHECK(id=1), url TEXT, first_seq INTEGER,
                generation INTEGER, status TEXT);
            INSERT OR IGNORE INTO target VALUES (1, NULL, 0, 0, 'Waiting for a destination');
            CREATE TABLE IF NOT EXISTS delivery (
                generation INTEGER, delivery_key TEXT, sent INTEGER, eligible REAL, PRIMARY KEY(generation, delivery_key));
        """)


def configure(url):
    if url:
        destination(url)
    with source() as db:
        first_seq = db.execute("SELECT COALESCE(MAX(seq), 0) FROM attempts").fetchone()[0]
    with state() as db, db:
        db.execute("""UPDATE target SET url=?, first_seq=?, generation=generation+1, status=?
                      WHERE id=1 AND url IS NOT ?""",
                   (url or None, first_seq, "Waiting for new accepted replay POSTs" if url else "Paused", url or None))


def relay_once(send=deliver):
    with state() as db:
        url, first_seq, generation = db.execute("SELECT url, first_seq, generation FROM target").fetchone()
        if not url:
            return
        delivery = {key: (sent, eligible) for key, sent, eligible in db.execute(
            "SELECT delivery_key, sent, eligible FROM delivery WHERE generation=?", (generation,))}
    with source() as db:
        candidates = db.execute("""SELECT kind, payload FROM attempts
                                   WHERE seq > ? AND receipt IS NOT NULL ORDER BY seq""", (first_seq,)).fetchall()
    for kind, payload in candidates:
        key = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        sent, eligible = delivery.get(key, (False, 0))
        if sent or eligible > time.time():
            continue
        with state() as db:
            if db.execute("SELECT generation FROM target").fetchone()[0] != generation:
                break
        try:
            sent, status = send(url, kind, payload, key)
        except (ValueError, OSError, http.client.HTTPException):
            sent, status = False, "Destination unavailable"
        eligible = time.time() + 30
        delivery[key] = sent, eligible
        with state() as db, db:
            db.execute("INSERT OR REPLACE INTO delivery VALUES (?, ?, ?, ?)", (generation, key, sent, eligible))
            db.execute("UPDATE target SET status=? WHERE generation=?", (status, generation))


def run_relay():
    while True:
        try:
            relay_once()
        except sqlite3.Error:
            # The replay volume may be initializing or temporarily locked.
            pass
        time.sleep(2)


class Handler(BaseHTTPRequestHandler):
    def respond(self, code, data, content_type="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; connect-src 'self' https:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(data)

    def reply(self, code, **values):
        self.respond(code, json.dumps(values).encode("utf-8"))

    def can_configure(self):
        supplied = self.headers.get("X-NVDA-Settings", "")
        if not re.fullmatch(r"[0-9a-f]{64}", supplied):
            return False
        try:
            expected = ACCESS_KEY.read_bytes().strip()
        except OSError:
            return False
        return hmac.compare_digest(supplied.encode("ascii"), expected)

    def do_GET(self):
        if self.path == "/destination":
            if not self.can_configure():
                self.reply(200, can_configure=False)
                return
            with state() as db:
                url, status = db.execute("SELECT url, status FROM target").fetchone()
            self.reply(200, can_configure=True, url=url, status=status)
            return
        assets = {"/": ("inspection.html", "text/html; charset=utf-8"),
                  "/inspection.js": ("inspection.js", "text/javascript; charset=utf-8"),
                  "/destination-demo": ("index.html", "text/html; charset=utf-8"),
                  "/destination.js": ("destination.js", "text/javascript; charset=utf-8"),
                  "/destination.css": ("destination.css", "text/css; charset=utf-8")}
        if self.path in assets:
            name, content_type = assets[self.path]
            self.respond(200, (ROOT / name).read_bytes(), content_type)
        else:
            self.reply(404, error="Not found")

    def do_POST(self):
        if self.path != "/destination":
            self.reply(404, error="Not found")
            return
        if (self.headers.get("Origin") != "https://" + self.headers.get("Host", "")
                or not self.can_configure()
                or self.headers.get_content_type() != "application/json"):
            self.reply(403, error="Open the private destination settings link to save changes.")
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 1024:
                raise ValueError("Enter a single HTTPS base URL.")
            value = json.loads(self.rfile.read(length))
            if not isinstance(value, dict) or not isinstance(value.get("url"), str):
                raise ValueError("Enter a single HTTPS base URL.")
            configure(value["url"].strip())
        except (ValueError, OSError):
            self.reply(400, error="Enter a reachable public HTTPS base URL, or leave it blank to pause.")
            return
        except sqlite3.Error:
            self.reply(503, error="Replay storage is unavailable. Try again shortly.")
            return
        self.reply(200, saved=True)


def main():
    initialize()
    Thread(target=run_relay, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()


if __name__ == "__main__":
    main()
