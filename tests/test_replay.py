import json
from datetime import datetime, timezone
from time import time

import httpx
import pytest

from src.model import Registry
from src.replay import Config, Listener, envelope
from src.store import Store
from tests.test_data import bar


def stamp(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z")


class Replay:
    def __init__(self, authorization="Bearer mock-token"):
        self.authorization = authorization
        self.event = {"session_id": "demo", "event_id": "evt1", "as_of": "2025-03-06",
                      "next_session": "2025-03-07", "deadline_utc": stamp(time() + 90), "symbol": "NVDA",
                      "mode": "REPLAY", "poll_seconds": 5, "phase": "OPEN"}
        self.bars = [bar("2025-03-05"), bar("2025-03-06")]
        self.predictions = {}
        self.evidence = {}
        self.lose_response = True
        self.receipt = {"receipt_id": "receipt", "accepted_at": stamp(time()), "status": "ACCEPTED"}
        self.race = False
        self.prediction_error = None
        self.posted = []

    def __call__(self, request):
        assert request.headers.get("authorization") == self.authorization
        if request.url.path == "/v1/session":
            return httpx.Response(200, json=self.event)
        if request.url.path == "/v1/bars":
            assert request.url.params["limit"] == "750"
            return httpx.Response(200, json={**{k: self.event[k] for k in ("session_id", "event_id", "as_of")},
                                            "bars": self.bars, **({"event_id": "new"} if self.race else {})})
        if request.url.path == "/v1/predictions":
            assert request.headers["content-type"] == "application/json"
            self.posted.append(request.content)
            if self.prediction_error:
                return httpx.Response(self.prediction_error, headers={"Retry-After": "30"})
            body = json.loads(request.content)
            assert set(body) == {"schema_version", "roll_no", "session_id", "event_id", "symbol", "as_of",
                                 "target_date", "status", "direction", "probability_up", "model_version",
                                 "model_sha256", "trained_through", "data_sha256", "drift_detected", "reason_code"}
            assert body["roll_no"] == "001"
            if body["event_id"] in self.predictions:
                assert self.predictions[body["event_id"]] == request.content
                return httpx.Response(200, json=self.receipt)
            self.predictions[body["event_id"]] = request.content
            if self.lose_response:
                raise httpx.ReadTimeout("lost acknowledgement")
            return httpx.Response(201, json=self.receipt)
        assert request.url.path == "/v1/agent-events"
        body = json.loads(request.content)
        assert set(body) == {"schema_version", "roll_no", "session_id", "event_id", "evidence_id", "timestamp_utc",
                             "action", "outcome", "model_version", "details"}
        if body["evidence_id"] in self.evidence:
            assert self.evidence[body["evidence_id"]] == request.content
            return httpx.Response(200, json=self.receipt)
        self.evidence[body["evidence_id"]] = request.content
        return httpx.Response(201, json=self.receipt)


def listener(tmp_path, mock):
    config = Config("001", "replay", tmp_path / "nvda.csv", tmp_path, "http://mock", "mock-token", "demo", 5, 750)
    return Listener(config, Store(tmp_path, "001", "demo"), Registry(tmp_path), [], transport=httpx.MockTransport(mock))


def test_url_only_discovers_session_and_recovers_exact_post(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKET_API_URL", "http://mock/v1/")
    monkeypatch.setenv("ROLL_NO", "001")
    for name in ("DATA_MODE", "MARKET_API_TOKEN", "SESSION_ID"):
        monkeypatch.delenv(name, raising=False)
    config = Config.load()
    assert (config.mode, config.url, config.token, config.session) == ("replay", "http://mock", "", "")
    mock = Replay(authorization=None)

    def new_listener():
        store = Store(tmp_path, config.roll_no, "")
        return Listener(config, store, Registry(tmp_path), [], transport=httpx.MockTransport(mock))

    now = time()
    first = new_listener()
    first.now = lambda: now
    mock.event["session_id"] = None
    with pytest.raises(ValueError, match="unexpected replay identity"):
        first.step()
    assert not mock.posted and not first.session_ready.is_set()

    mock.event["session_id"] = "demo"
    first.step()
    assert first.session_ready.is_set() and first.store.identity == ("001", "demo")
    assert json.loads(mock.posted[0])["session_id"] == "demo"
    assert Store(tmp_path, "001", "").get("market_session_binding") == {"url": "http://mock", "session_id": "demo"}

    mock.event["phase"] = "CLOSED"
    restarted = new_listener()
    restarted.now = lambda: now + 2
    restarted.step()
    assert mock.posted[0] == mock.posted[1]
    assert restarted.store.get("last_receipt_id") == "receipt"
    for item in restarted.store.pending("evidence"):
        restarted.send(item)
    assert any(json.loads(post)["session_id"] == "demo" for post in mock.evidence.values())

    mock.event.update(session_id="another-session", event_id="evt2", phase="OPEN")
    restarted.step()
    assert not restarted.session_ready.is_set() and len(mock.posted) == 2


def test_mode_selection_and_bearer_tls_requirement(monkeypatch):
    for name in ("MARKET_API_URL", "DATA_MODE", "MARKET_API_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    assert Config.load().mode == "offline"
    monkeypatch.setenv("MARKET_API_URL", "http://lab.example.com")
    assert Config.load().mode == "replay"
    monkeypatch.setenv("MARKET_API_TOKEN", "legacy-token")
    with pytest.raises(ValueError, match="requires HTTPS"):
        Config.load()
    monkeypatch.setenv("DATA_MODE", "offline")
    assert Config.load().mode == "offline"


def test_restart_recovers_exact_payload_in_closed_and_evidence_after_finished(tmp_path):
    mock = Replay()
    first = listener(tmp_path, mock)
    first.step()
    assert len(mock.predictions) == 1
    assert first.store.latest()["reason_code"] == "MODEL_UNAVAILABLE"
    assert first.store.item("prediction", "evt1")["receipt"] is None
    mock.event["phase"] = "CLOSED"
    restarted = listener(tmp_path, mock)
    restarted.now = lambda: time() + 2
    restarted.step()
    restarted.step()
    assert restarted.store.get("last_receipt_id") == "receipt"
    mock.event.update(phase="FINISHED", event_id=None, as_of="2025-03-07", next_session=None, deadline_utc=None)
    mock.bars.append(bar("2025-03-07"))
    restarted.step()
    assert restarted.finished.is_set()
    for item in restarted.store.pending("evidence"):
        restarted.send(item)
    assert any(json.loads(payload)["action"] == "DRIFT_CHECK" for payload in mock.evidence.values())
    output = [json.loads(line) for line in (tmp_path / "predictions.jsonl").read_text().splitlines()]
    assert [record["http_status"] for record in output] == [None, 200]
    assert output[0]["payload"] == output[1]["payload"]
    assert not restarted.store.pending("evidence")


def test_snapshot_race_then_invalid_abstention(tmp_path):
    mock = Replay()
    mock.race = True
    app = listener(tmp_path, mock)
    app.step()
    assert not mock.predictions
    mock.race = False
    mock.lose_response = False
    mock.bars[-1]["close"] = None
    app.step()
    assert app.store.latest()["reason_code"] == "INVALID_DATA"
    assert app.store.latest()["data_sha256"]
    assert app.store.get("last_receipt_id") == "receipt"
    assert len(list((tmp_path / "snapshots").glob("*.json"))) == 2


def test_tie_probability_is_down(tmp_path):
    mock = Replay()
    app = listener(tmp_path, mock)
    assert envelope(app.config, mock.event, {}, "digest", False, .5)["direction"] == "DOWN"


@pytest.mark.parametrize("status", (429, 503))
def test_retry_after_and_deadline(tmp_path, status):
    mock = Replay()
    mock.prediction_error = status
    mock.lose_response = False
    app = listener(tmp_path, mock)
    app.step()
    assert len(mock.posted) == 1 and not mock.predictions
    app.step()
    assert len(mock.posted) == 1
    app.now = lambda: time() + 31
    mock.prediction_error = None
    app.step()
    assert len(mock.posted) == 2 and mock.posted[0] == mock.posted[1]
    mock.event.update(event_id="too-late", deadline_utc=stamp(time() - 10))
    app.step()
    assert len(mock.posted) == 2


@pytest.mark.parametrize("status", (401, 403, 409, 422))
def test_permanent_prediction_errors_stop_identical_retries(tmp_path, status):
    mock = Replay()
    mock.prediction_error = status
    app = listener(tmp_path, mock)
    app.step()
    app.step()
    assert len(mock.posted) == 1
    item = app.store.item("prediction", "evt1")
    assert item["stopped"] and item["receipt"] is None
    attempt = json.loads((tmp_path / "predictions.jsonl").read_text().splitlines()[0])
    assert attempt["http_status"] == status and attempt["receipt"] is None


def test_evidence_deadline_stops_uploads(tmp_path):
    mock = Replay()
    app = listener(tmp_path, mock)
    app.store.event("evt1", "DRIFT_CHECK", "CLEAR")
    app.evidence_cutoff = time() - 1
    app.send(app.store.pending("evidence")[0])
    assert not mock.evidence

@pytest.mark.parametrize("status", (429, 503, 409, None))
def test_finished_recovery_persists_retry_and_receipt(tmp_path, status):
    now = time()
    mock = Replay()
    first = listener(tmp_path, mock)
    first.now = lambda: now
    first.step()
    mock.event.update(phase="FINISHED", event_id=None, as_of="2025-03-07", next_session=None, deadline_utc=None,
                      evidence_deadline_utc=stamp(now + (12 if status is None else 60)))
    mock.bars.append(bar("2025-03-07"))
    mock.prediction_error = status or 503
    now += 5
    first.step()
    assert first.finished.is_set() and len(mock.posted) == 2
    restarted = listener(tmp_path, mock)
    restarted.now = lambda: now
    assert restarted.finished.is_set()
    restarted.step()
    assert len(mock.posted) == 2
    mock.prediction_error = None
    now += 31
    restarted.step()
    item = restarted.store.item("prediction", "evt1")
    if status == 409:
        assert item["stopped"] and not item["receipt"]
        assert len(mock.posted) == 2
    elif status is None:
        assert not item["receipt"] and len(mock.posted) == 2
        assert restarted.store.get("unresolved_prediction_receipts") == ["evt1"]
    else:
        assert json.loads(item["receipt"]) == mock.receipt
        assert len(mock.predictions) == len(set(mock.posted)) == 1
        attempts = [json.loads(line) for line in (tmp_path / "predictions.jsonl").read_text().splitlines()]
        assert [a["http_status"] for a in attempts] == [None, status, 200]
        assert attempts[-1]["receipt"] == mock.receipt


def test_holiday_metadata_repolls_and_malformed_bar_is_archived(tmp_path):
    mock = Replay()
    mock.event.update(as_of="2017-12-22", next_session="2017-12-25")
    app = listener(tmp_path, mock)
    app.step()
    assert not mock.posted
    assert b"INVALID_EVENT_METADATA" in (tmp_path / "agent_events.jsonl").read_bytes()
    mock.event.update(as_of="2017-12-26", next_session="2017-12-27")
    mock.bars = [bar("2017-12-22"), bar("2017-12-25"), bar("2017-12-26")]
    mock.lose_response = False
    app.step()
    payload = app.store.latest()
    assert payload["reason_code"] == "INVALID_DATA" and payload["data_sha256"]
    assert payload["target_date"] == "2017-12-27"
    assert list((tmp_path / "snapshots").glob("*.json"))



def test_missing_replay_session_is_quality_failure(tmp_path):
    mock = Replay()
    mock.lose_response = False
    mock.bars = [bar("2025-03-04"), bar("2025-03-06")]
    agent = listener(tmp_path, mock)
    agent.step()
    decision = agent.store.latest()
    assert decision["reason_code"] == "INVALID_DATA" and not decision["drift_detected"]
    snapshot = agent.store.get("market_snapshot")
    assert snapshot["quality"] == "INVALID" and snapshot["current"] is None
    assert "missing a trading session" in snapshot["error"]
