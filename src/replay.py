"""Instructor replay polling and deadline-aware delivery."""

import json
import math
import os
from contextlib import nullcontext
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from threading import Event, Thread
from time import monotonic, time

import httpx

from src.data import FIELDS, InvalidData, canonical_hash, merge_history, session_date, validate
from src.model import FEATURES, features, probabilities


@dataclass(frozen=True)
class Config:
    roll_no: str
    mode: str
    dataset: Path
    evidence: Path
    url: str
    token: str
    session: str
    poll: float
    limit: int
    evidence_deadline: str = ""

    @classmethod
    def load(cls):
        base_url = os.getenv("MARKET_API_URL", "").strip().rstrip("/").removesuffix("/v1")
        mode = os.getenv("DATA_MODE", "").strip() or ("replay" if base_url else "offline")
        value = cls(os.getenv("ROLL_NO", "23I-0630"), mode,
                    Path(os.getenv("DATASET_PATH", "/data/nvda.csv")), Path(os.getenv("EVIDENCE_PATH", "/evidence")),
                    base_url, os.getenv("MARKET_API_TOKEN", "").strip(),
                    os.getenv("SESSION_ID", "").strip(), float(os.getenv("POLL_SECONDS", "5")),
                    int(os.getenv("BARS_LIMIT", "750")), os.getenv("EVIDENCE_DEADLINE_UTC", ""))
        if value.mode not in ("offline", "replay") or not value.roll_no.strip():
            raise ValueError("set valid DATA_MODE and ROLL_NO")
        if not math.isfinite(value.poll) or value.poll <= 0 or not 1 <= value.limit <= 1500:
            raise ValueError("invalid POLL_SECONDS or BARS_LIMIT")
        if value.mode == "replay":
            url = httpx.URL(value.url)
            if url.scheme not in ("http", "https") or not url.host or url.userinfo or url.query or url.fragment:
                raise ValueError("replay requires an HTTP(S) MARKET_API_URL without embedded credentials, query or fragment")
            if value.token and url.scheme == "http" and url.host not in ("localhost", "127.0.0.1", "mock"):
                raise ValueError("MARKET_API_TOKEN requires HTTPS outside local development")
        return value


def epoch(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("expected timezone")
    return parsed.timestamp()


def retry_after(response, now, fallback):
    value = response.headers.get("Retry-After")
    if value:
        try:
            return max(0.0, float(value))
        except ValueError:
            try:
                return max(0.0, parsedate_to_datetime(value).timestamp() - now)
            except (TypeError, ValueError):
                pass
    return fallback


def envelope(config, event, manifest, sha, drift, probability=None, reason="OK"):
    return {"schema_version": "1.0", "roll_no": config.roll_no, "session_id": config.session,
            "event_id": event["event_id"], "symbol": "NVDA", "as_of": event["as_of"],
            "target_date": event["next_session"], "status": "PREDICTED" if probability is not None else "ABSTAINED",
            "direction": None if probability is None else ("UP" if probability > .5 else "DOWN"),
            "probability_up": probability, "model_version": manifest.get("model_version"),
            "model_sha256": manifest.get("model_sha256"), "trained_through": manifest.get("trained_through"),
            "data_sha256": sha, "drift_detected": drift, "reason_code": reason}


class Listener:
    def __init__(self, config, store, registry, history, policy=None, transport=None):
        self.config, self.store, self.registry = config, store, registry
        self.history = history
        self.policy = policy
        self.stop = Event()
        self.finished = Event()
        self.session_ready = Event()
        headers = {"Authorization": f"Bearer {config.token}"} if config.token else {}
        self.client = httpx.Client(base_url=config.url, headers=headers,
                                   transport=transport, timeout=5, follow_redirects=False)
        self.poll = config.poll
        self.restore_session_state()
        if self.finished.is_set():
            self.session_ready.set()

    def restore_session_state(self):
        store = self.store
        self.history = store.get("history", self.history)
        if store.get("replay_finished"):
            self.finished.set()
        self.server_offset = store.get("market_clock_offset", 0.0)
        self.evidence_cutoff = store.get("evidence_cutoff")
        self.error_until = store.get("market_poll_retry_at", 0.0) if self.config.session else 0.0

    def now(self):
        return time() + self.server_offset

    def trace(self, event, action, outcome, model=None, **details):
        self.store.put("last_action", action)
        return self.store.event(event, action, outcome, model, details)

    def run(self):
        sender = Thread(target=self.flush_evidence, daemon=True)
        sender.start()
        try:
            while not self.stop.is_set():
                try:
                    self.step()
                except (httpx.HTTPError, InvalidData, ValueError, KeyError, TypeError) as error:
                    self.trace(None, "ERROR", "POLL_FAILED", error=type(error).__name__)
                pending = [self.eligible_at(row) for row in self.store.pending("prediction")]
                retry_delay = max(.05, min(pending, default=math.inf) - self.now())
                delay = min(self.poll, retry_delay) if any(at > self.now() for at in pending) else self.poll
                finished_recovery = not pending or (
                    self.evidence_cutoff is not None and self.now() >= self.evidence_cutoff)
                if self.finished.is_set() and (finished_recovery or not self.recovery_pending()):
                    self.stop.wait()
                else:
                    self.stop.wait(max(.05, self.error_until - self.now(), delay))
        finally:
            sender.join(timeout=6)
            self.client.close()

    def flush_evidence(self):
        while not self.stop.is_set():
            if not self.session_ready.wait(.25):
                continue
            if self.evidence_cutoff is not None and self.now() >= self.evidence_cutoff:
                break
            for item in self.store.pending("evidence"):
                if self.evidence_cutoff is not None and self.now() >= self.evidence_cutoff:
                    break
                self.send(item)
            self.stop.wait(.25)

    def step(self):
        if self.finished.is_set():
            self.recover_finished()
            return
        if self.now() < self.error_until:
            return
        response = self.client.get("/v1/session")
        if response.status_code in (401, 403, 429, 503):
            self.error_until = self.now() + retry_after(response, self.now(), self.poll)
            if self.config.session:
                self.store.put("market_poll_retry_at", self.error_until)
            self.trace(None, "ERROR", "SESSION_HTTP_ERROR", http_status=response.status_code)
            return
        response.raise_for_status()
        event = response.json()
        phase = event["phase"]
        session_id = event.get("session_id")
        if (not isinstance(session_id, str) or not session_id.strip() or
                event["symbol"] != "NVDA" or event["mode"] != "REPLAY" or
                phase not in ("WAITING", "OPEN", "CLOSED", "FINISHED")):
            raise ValueError("unexpected replay identity")
        if self.config.session and session_id != self.config.session:
            self.session_ready.clear()
            self.trace(None, "ERROR", "SESSION_ID_MISMATCH")
            return
        if not self.config.session:
            self.store.bind_market_session(self.config.url, session_id)
            self.config = replace(self.config, session=session_id)
            self.restore_session_state()
        if "Date" in response.headers:
            self.server_offset = parsedate_to_datetime(response.headers["Date"]).timestamp() - time()
            self.store.put("market_clock_offset", self.server_offset)
        interval = event.get("poll_seconds")
        if type(interval) in (int, float) and math.isfinite(interval) and interval > 0:
            self.poll = interval
        if event.get("evidence_deadline_utc") or self.config.evidence_deadline:
            self.evidence_cutoff = epoch(event.get("evidence_deadline_utc") or self.config.evidence_deadline)
            self.store.put("evidence_cutoff", self.evidence_cutoff)
        self.session_ready.set()
        if self.finished.is_set():
            self.recover_finished()
            return
        self.store.put("state", phase)
        if phase in ("OPEN", "CLOSED"):
            try:
                if session_date(event["next_session"]) <= session_date(event["as_of"]):
                    raise InvalidData("target must follow as_of")
            except InvalidData as error:
                self.trace(event["event_id"], "ERROR", "INVALID_EVENT_METADATA", error=str(error))
                return
            self.store.put("last_event_id", event["event_id"])
        self.store.put("market_session", {key: event.get(key) for key in
                                         ("session_id", "phase", "event_id", "as_of", "next_session", "deadline_utc")})
        if phase == "WAITING":
            return
        if phase == "FINISHED":
            if not self.finalize(event):
                return
            if self.evidence_cutoff is None:
                self.evidence_cutoff = self.now() + 600
                self.store.put("evidence_cutoff", self.evidence_cutoff)
            self.store.put("replay_finished", True)
            self.finished.set()
            self.recover_finished()
            return
        event_id = event["event_id"]
        for earlier in self.store.pending("prediction"):
            if earlier["id"] != event_id and self.store.latest_event_attempt(earlier["id"]):
                # Recover old acknowledgements after handling the active deadline.
                self.store.put("receipt_recovery_pending", True)
                break
        item = self.store.item("prediction", event_id)
        if item:
            if not item["receipt"] and not item["stopped"] and (phase == "OPEN" or self.store.latest_event_attempt(event_id)):
                self.send(item, recovery=phase == "CLOSED")
        elif phase == "OPEN":
            self.process(event)
        if phase == "CLOSED" and self.store.get("receipt_recovery_pending"):
            for earlier in self.store.pending("prediction"):
                if earlier["id"] != event_id and self.store.latest_event_attempt(earlier["id"]):
                    self.send(earlier, recovery=True)

    def fetch(self, event):
        timeout = 5
        if event.get("deadline_utc"):
            timeout = min(timeout, max(.05, epoch(event["deadline_utc"]) - self.now()))
        result = self.client.get("/v1/bars", params={"limit": self.config.limit}, timeout=timeout)
        if result.status_code in (429, 503):
            self.error_until = self.now() + retry_after(result, self.now(), min(self.poll, 1))
            self.store.put("market_poll_retry_at", self.error_until)
            self.trace(event["event_id"], "FETCH", "RETRY", http_status=result.status_code)
            return None, None
        result.raise_for_status()
        reference = self.store.snapshot(result.content)
        body = result.json()
        if not isinstance(body, dict) or any(body.get(key) != event.get(key) for key in ("session_id", "event_id", "as_of")):
            self.trace(event["event_id"], "FETCH", "IDENTITY_MISMATCH", snapshot=reference)
            return None, None
        self.trace(event["event_id"], "FETCH", "OK", snapshot=reference)
        return body, reference

    def update_history(self, bars):
        self.history = merge_history(self.history, bars)
        self.store.put("history", self.history)
        dates = {row["date"]: row["close"] for row in self.history}
        labels = {}
        for accepted in self.store.accepted_predictions():
            start, target = accepted["as_of"], accepted["target_date"]
            if accepted["status"] == "PREDICTED" and start in dates and target in dates:
                labels[accepted["event_id"]] = {"target_date": target, "truth": int(dates[target] > dates[start]),
                                                "probability": accepted["probability_up"],
                                                "model_version": accepted["model_version"]}
        self.store.put("matured", labels)

    def record_snapshot(self, event, quality, bars=None, error=None):
        inspection = {"event_id": event["event_id"], "as_of": event["as_of"], "quality": quality,
                      "current": None, "previous": None, "error": error}
        if bars:
            inspection["current"] = {key: bars[-1][key] for key in FIELDS}
            if len(bars) > 1:
                inspection["previous"] = {key: bars[-2][key] for key in FIELDS}
        with self.policy.lock if self.policy else nullcontext():
            self.store.put("market_snapshot", inspection)

    def finalize(self, event):
        self.record_snapshot(event, "PENDING")
        result, reference = self.fetch(event)
        if result is None:
            return False
        try:
            bars = validate(result.get("bars"), event["as_of"], contiguous=True)
            self.update_history(bars)
        except InvalidData as error:
            self.record_snapshot(event, "INVALID", error=str(error))
            self.trace(None, "VALIDATE", "INVALID", error=str(error), snapshot=reference)
            self.trace(None, "DRIFT_CHECK", "UNASSESSABLE", reason="INVALID_DATA")
            self.store.put("drift_detected", False)
        else:
            self.record_snapshot(event, "VALID", bars)
        return True

    def recovery_pending(self):
        return [item for item in self.store.pending("prediction")
                if self.store.latest_event_attempt(item["id"])]

    def recover_finished(self):
        remaining = self.recovery_pending()
        if self.evidence_cutoff is not None and self.now() >= self.evidence_cutoff:
            unresolved = [item["id"] for item in remaining]
            if unresolved and self.store.get("unresolved_prediction_receipts") != unresolved:
                self.trace(None, "ERROR", "PREDICTION_RECEIPT_RECOVERY_EXPIRED", event_ids=unresolved)
                self.store.put("unresolved_prediction_receipts", unresolved)
            return
        for item in remaining:
            if self.evidence_cutoff is not None and self.now() >= self.evidence_cutoff:
                break
            if self.send(item, recovery=True) and self.history:
                self.update_history(self.history)

    def process(self, event):
        started = monotonic()
        deadline = epoch(event["deadline_utc"])
        if self.now() >= deadline:
            return
        event_id = event["event_id"]
        self.record_snapshot(event, "PENDING")
        result, reference = self.fetch(event)
        if result is None:
            return
        manifest, model = self.registry.serving()
        if manifest and manifest["trained_through"] > event["as_of"]:
            manifest, model = None, None
        manifest = manifest or {}
        version = manifest.get("model_version")
        probability, sha, reason = None, None, "OK"
        drift = False
        try:
            bars = result.get("bars")
            try:
                sha = canonical_hash(bars)
            except (ValueError, TypeError, UnicodeError) as error:
                raise InvalidData("snapshot cannot be canonically serialized") from error
            if len(bars) > 1500:
                raise InvalidData("more than 1500 bars")
            validate(bars, event["as_of"], contiguous=True)
            self.update_history(bars)
            self.record_snapshot(event, "VALID", bars)
            self.trace(event_id, "VALIDATE", "OK", version, rows=len(bars), data_sha256=sha)
        except InvalidData as error:
            reason = "INVALID_DATA"
            self.record_snapshot(event, "INVALID", error=str(error))
            self.trace(event_id, "VALIDATE", "INVALID", version, error=str(error), snapshot=reference, data_sha256=sha)
            self.trace(event_id, "DRIFT_CHECK", "UNASSESSABLE", version, reason=reason)
        else:
            visible = [bar for bar in self.history if bar["date"] <= event["as_of"]]
            frame = features(visible)
            if self.policy:
                drift = self.policy.observe(event_id, visible, frame, manifest)
            else:
                self.trace(event_id, "DRIFT_CHECK", "UNASSESSABLE", version, reason="policy unavailable")
            latest = frame.tail(1)
            if model is None:
                reason = "MODEL_UNAVAILABLE"
            elif latest.empty or latest.index[-1] != event["as_of"] or latest[list(FEATURES)].isna().any(axis=None):
                reason = "INSUFFICIENT_DATA"
            else:
                try:
                    probability = float(probabilities(model, latest)[0])
                except (ValueError, TypeError, IndexError) as error:
                    self.trace(event_id, "ERROR", "PREDICT_FAILED", version, error=type(error).__name__)
                if probability is None or not 0 <= probability <= 1:
                    probability, reason = None, "MODEL_UNAVAILABLE"
        self.store.put("drift_detected", drift)
        payload = envelope(self.config, event, manifest, sha, drift, probability, reason)
        item = self.store.prediction(payload, event["deadline_utc"])
        self.trace(event_id, "PREDICT" if probability is not None else "ABSTAIN", reason, version,
                   snapshot=reference, data_sha256=sha)
        self.send(item, started=started)

    def eligible_at(self, item):
        prefix = f"retry_at:{item['kind']}:"
        return max(self.store.get(prefix + "all", 0.0), self.store.get(prefix + "id:" + item["id"], 0.0))

    def send(self, item, recovery=False, started=None):
        kind = item["kind"]
        now = self.now()
        prefix = f"retry_at:{kind}:"
        key = prefix + "id:" + item["id"]
        throttle = prefix + "all"
        retry = {}
        if now < self.eligible_at(item):
            return
        deadline = epoch(item["deadline"]) if item["deadline"] else self.evidence_cutoff
        if deadline is not None and now >= deadline and not recovery:
            return
        path = "/v1/predictions" if kind == "prediction" else "/v1/agent-events"
        timeout = min(5, max(.05, deadline - now)) if deadline and not recovery else 5
        attempt = self.store.begin_attempt(item)
        status, receipt, permanent, error = None, None, False, None
        try:
            response = self.client.post(path, content=item["payload"].encode(), headers={"Content-Type": "application/json"}, timeout=timeout)
            status = response.status_code
            if status in (200, 201):
                value = response.json()
                if (isinstance(value, dict) and value.get("status") == "ACCEPTED" and value.get("receipt_id")
                        and epoch(value["accepted_at"])):
                    receipt = value
                else:
                    error = "invalid receipt"
            else:
                error = f"HTTP {status}"
                permanent = status not in (429, 503)
                if status == 429:
                    retry[throttle] = now + retry_after(response, now, 1)
                elif status == 503:
                    retry[key] = now + retry_after(response, now, 1)
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as failure:
            error = type(failure).__name__
        if error and not permanent:
            retry[key] = max(retry.get(key, 0), now + 1)
        self.store.finish_attempt(attempt, item, status, receipt, error, permanent,
                                  monotonic() - started if started is not None else None, retry=retry)
        if kind == "prediction":
            payload = json.loads(item["payload"])
            self.trace(item["id"], "SUBMIT", "ACCEPTED" if receipt else "FAILED", payload["model_version"],
                       http_status=status, receipt_id=receipt.get("receipt_id") if receipt else None, error=error)
            if receipt:
                if self.store.get("last_event_id") == item["id"] or not self.store.get("last_receipt_id"):
                    self.store.put("last_receipt_id", receipt["receipt_id"])
        return receipt
