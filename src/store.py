"""Transactional state, immutable outbound payloads, and recoverable JSONL exports."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from uuid import uuid4

from src.data import compact, digest
from src.model import atomic_write


def utc_now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class Store:
    def __init__(self, root, roll_no, session_id):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.identity = (roll_no, session_id)
        self.export_lock = Lock()
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS outbound (
                    kind TEXT, roll TEXT, session TEXT, id TEXT, payload TEXT, deadline TEXT,
                    receipt TEXT, stopped INTEGER DEFAULT 0, latency REAL,
                    PRIMARY KEY(kind, roll, session, id));
                CREATE TABLE IF NOT EXISTS attempts (
                    seq INTEGER PRIMARY KEY, kind TEXT, payload TEXT, attempt_no INTEGER,
                    timestamp_utc TEXT, http_status INTEGER, receipt TEXT, error TEXT);
                CREATE TABLE IF NOT EXISTS trace (seq INTEGER PRIMARY KEY, value TEXT);
                CREATE TABLE IF NOT EXISTS state (
                    roll TEXT, session TEXT, key TEXT, value TEXT, PRIMARY KEY(roll,session,key));
            """)
        self.export()

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.root / "agent.sqlite3", timeout=20)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @contextmanager
    def transaction(self):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            yield db
        self.export()

    def get(self, key, default=None, *, db=None):
        if db is None:
            with self.connect() as db:
                return self.get(key, default, db=db)
        row = db.execute("SELECT value FROM state WHERE roll=? AND session=? AND key=?", (*self.identity, key)).fetchone()
        return json.loads(row[0]) if row else default

    def put(self, key, value, *, db=None):
        if db is None:
            with self.connect() as db:
                return self.put(key, value, db=db)
        db.execute("INSERT OR REPLACE INTO state VALUES (?,?,?,?)", (*self.identity, key, compact(value)))

    def bind_market_session(self, url, session_id):
        roll, current = self.identity
        if current and current != session_id:
            raise ValueError("a running listener cannot switch replay sessions")
        self.put("market_session_binding", {"url": url, "session_id": session_id})
        self.identity = (roll, session_id)

    def snapshot(self, raw):
        sha = digest(raw)
        path = self.root / "snapshots" / f"{sha}.json"
        if not path.exists():
            atomic_write(path, raw)
        return f"snapshots/{sha}.json"

    def event(self, event_id, action, outcome, model_version=None, details=None, *, db=None):
        if db is None:
            with self.transaction() as db:
                return self.event(event_id, action, outcome, model_version, details, db=db)
        roll, session = self.identity
        record = {"timestamp_utc": utc_now(), "roll_no": roll, "session_id": session, "event_id": event_id,
                  "action": action, "outcome": outcome, "model_version": model_version, "details": details or {}}
        evidence_id = uuid4().hex
        envelope = {"schema_version": "1.0", "evidence_id": evidence_id, **record}
        payload = compact(envelope)
        if len(payload.encode()) > 65536:
            raise ValueError("operational evidence exceeds 64 KiB")
        db.execute("INSERT INTO trace(value) VALUES (?)", (compact(record),))
        if session:
            db.execute("INSERT INTO outbound(kind,roll,session,id,payload) VALUES ('evidence',?,?,?,?)",
                       (roll, session, evidence_id, payload))
        return evidence_id

    def prediction(self, payload, deadline):
        with self.connect() as db:
            db.execute("INSERT OR IGNORE INTO outbound(kind,roll,session,id,payload,deadline) VALUES ('prediction',?,?,?,?,?)",
                       (*self.identity, payload["event_id"], compact(payload), deadline))
        return self.item("prediction", payload["event_id"])

    def has_promotion(self, trigger):
        with self.connect() as db:
            return db.execute("""SELECT 1 FROM trace WHERE json_extract(value, '$.action')='PROMOTE'
                                  AND json_extract(value, '$.roll_no')=?
                                  AND json_extract(value, '$.session_id')=?
                                  AND json_extract(value, '$.details.trigger_evidence_id')=? LIMIT 1""",
                              (*self.identity, trigger)).fetchone() is not None

    def item(self, kind, identifier):
        with self.connect() as db:
            return db.execute("SELECT * FROM outbound WHERE kind=? AND roll=? AND session=? AND id=?",
                              (kind, *self.identity, identifier)).fetchone()

    def pending(self, kind):
        with self.connect() as db:
            return db.execute("SELECT * FROM outbound WHERE kind=? AND roll=? AND session=? AND receipt IS NULL AND stopped=0 ORDER BY rowid",
                              (kind, *self.identity)).fetchall()

    def begin_attempt(self, item):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            number = db.execute("SELECT count(*) FROM attempts WHERE kind=? AND payload=?",
                                (item["kind"], item["payload"])).fetchone()[0] + 1
            return db.execute("INSERT INTO attempts(kind,payload,attempt_no,timestamp_utc,error) VALUES (?,?,?,?,?)",
                              (item["kind"], item["payload"], number, utc_now(), "acknowledgement unknown")).lastrowid

    def finish_attempt(self, attempt, item, status, receipt, error, permanent, latency=None, retry=None):
        body = compact(receipt) if receipt else None
        with self.connect() as db:
            db.execute("UPDATE attempts SET http_status=?,receipt=?,error=? WHERE seq=?", (status, body, error, attempt))
            db.execute("""UPDATE outbound SET receipt=COALESCE(receipt,?), stopped=?, latency=COALESCE(latency,?)
                          WHERE kind=? AND roll=? AND session=? AND id=?""",
                       (body, int(permanent), latency, item["kind"], *self.identity, item["id"]))
            if retry:
                for key, eligible_at in retry.items():
                    self.put(key, eligible_at, db=db)
        self.export()

    def latest(self):
        with self.connect() as db:
            rows = db.execute("SELECT payload FROM attempts WHERE kind='prediction' ORDER BY seq DESC").fetchall()
        return next((payload for row in rows if ((payload := json.loads(row[0]))["roll_no"],
                                                payload["session_id"]) == self.identity), None)

    def latest_event_attempt(self, event_id):
        item = self.item("prediction", event_id)
        if item is None:
            return False
        with self.connect() as db:
            return db.execute("SELECT 1 FROM attempts WHERE kind='prediction' AND payload=? LIMIT 1",
                              (item["payload"],)).fetchone() is not None

    def accepted_predictions(self):
        with self.connect() as db:
            return [json.loads(row[0]) for row in db.execute(
                "SELECT payload FROM outbound WHERE kind='prediction' AND roll=? AND session=? AND receipt IS NOT NULL",
                self.identity)]

    def export(self):
        with self.export_lock, self.connect() as db:
            outputs = {"agent_events.jsonl": [row[0] for row in db.execute("SELECT value FROM trace ORDER BY seq")],
                       "agent_receipts.jsonl": [], "predictions.jsonl": []}
            for row in db.execute("SELECT * FROM attempts ORDER BY seq"):
                payload = json.loads(row["payload"])
                record = {key: row[key] for key in ("timestamp_utc", "http_status", "error")}
                record.update(payload=payload, receipt=json.loads(row["receipt"]) if row["receipt"] else None)
                if row["kind"] == "prediction":
                    record.update({key: payload[key] for key in ("roll_no", "session_id", "event_id")})
                    record["attempt_no"] = row["attempt_no"]
                    name = "predictions.jsonl"
                else:
                    name = "agent_receipts.jsonl"
                outputs[name].append(compact(record))
            for name, lines in outputs.items():
                atomic_write(self.root / name, ("".join(line + "\n" for line in lines)).encode("utf-8"))
