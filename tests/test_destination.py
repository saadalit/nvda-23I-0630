import http.client
import importlib.util
import json
import socket
import sqlite3
from pathlib import Path
from threading import Thread

import pytest


def load():
    source = Path(__file__).resolve().parents[1] / "aws" / "relay" / "relay.py"
    if not source.exists():
        pytest.skip("optional course overlay is not in the grading image")
    spec = importlib.util.spec_from_file_location("course_relay", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("url", ["http://example.com", "https://user:pass@example.com", "https://example.com/?secret=yes",
                                 "https://example.com/../private", "https://example.com/#fragment"])
def test_destination_requires_public_https_base(url):
    with pytest.raises(ValueError):
        load().destination(url)


@pytest.mark.parametrize("address", ["127.0.0.1", "169.254.169.254", "10.0.0.3", "::1"])
def test_destination_rejects_nonpublic_dns(monkeypatch, address):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [(0, 0, 0, "", (address, 443))])
    with pytest.raises(ValueError, match="public"):
        load().destination("https://api.example.com")


def test_copies_new_accepted_payloads_once_and_change_applies_to_future(tmp_path, monkeypatch):
    relay = load()
    monkeypatch.setattr(relay, "SOURCE", tmp_path / "live.sqlite3")
    monkeypatch.setattr(relay, "STATE", tmp_path / "relay.sqlite3")
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [(0, 0, 0, "", ("1.1.1.1", 443))])
    relay.initialize()
    with sqlite3.connect(relay.SOURCE) as db:
        db.execute("CREATE TABLE attempts (seq INTEGER PRIMARY KEY, kind TEXT, payload TEXT, receipt TEXT)")
        db.execute("INSERT INTO attempts(kind,payload,receipt) VALUES ('prediction','{}','old')")
    relay.configure("https://api.example.com")
    expected = {"prediction": json.dumps({"event_id": "evt-1"}),
                "evidence": json.dumps({"event_id": "evt-1", "evidence_id": "drift-1"})}
    with sqlite3.connect(relay.SOURCE) as db:
        db.executemany("INSERT INTO attempts(kind,payload,receipt) VALUES (?,?, 'receipt')",
                       [*expected.items(), ("prediction", expected["prediction"])])
        db.execute("INSERT INTO attempts(kind,payload,receipt) VALUES ('prediction','{}',NULL)")
    copied = []

    def capture(url, kind, payload, key):
        copied.append((url, kind, payload, key))
        return True, "accepted"

    relay.relay_once(capture)
    relay.relay_once(capture)
    assert [(kind, payload) for _, kind, payload, _ in copied] == list(expected.items())
    assert all(url == "https://api.example.com" for url, *_ in copied)
    relay.configure("https://next.example.com/base")
    relay.relay_once(capture)
    assert len(copied) == 2
    with sqlite3.connect(relay.SOURCE) as db:
        db.execute("INSERT INTO attempts(kind,payload,receipt) VALUES ('evidence','new','receipt')")
    relay.relay_once(capture)
    assert copied[-1][:3] == ("https://next.example.com/base", "evidence", "new")



def test_public_prompt_and_private_destination_changes(tmp_path, monkeypatch):
    relay = load()
    monkeypatch.setattr(relay, "ACCESS_KEY", tmp_path / "key")
    monkeypatch.setattr(relay, "STATE", tmp_path / "relay.sqlite3")
    key = "a" * 64
    relay.ACCESS_KEY.write_text(key)
    relay.initialize()
    with relay.state() as db, db:
        db.execute("UPDATE target SET url='https://private.example.com'")
    changes = []
    monkeypatch.setattr(relay, "configure", changes.append)
    with relay.ThreadingHTTPServer(("127.0.0.1", 0), relay.Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            def request(method, path, headers=None):
                connection = http.client.HTTPConnection(*server.server_address, timeout=3)
                try:
                    body = '{"url":"https://receiver.example.com"}' if method == "POST" else None
                    connection.request(method, path, body=body, headers=headers or {})
                    response = connection.getresponse()
                    return response.status, response.read()
                finally:
                    connection.close()

            assert request("GET", "/destination") == (200, b'{"can_configure": false}')
            owner = {"Content-Type": "application/json", "X-NVDA-Settings": key}
            code, body = request("GET", "/destination", owner)
            assert code == 200 and json.loads(body)["url"] == "https://private.example.com"
            assert request("POST", "/destination", owner)[0] == 403
            origin = f"https://127.0.0.1:{server.server_port}"
            assert request("POST", "/destination", owner | {"Origin": origin, "X-NVDA-Settings": "1"})[0] == 403
            assert request("POST", "/destination", owner | {"Origin": origin})[0] == 200
            assert changes == ["https://receiver.example.com"]
        finally:
            server.shutdown()
            thread.join()
