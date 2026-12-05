import json

import exchange_calendars as calendars
import numpy as np
import pytest

from src.model import Registry, features, fit, labeled
from src.policy import Policy, volume_skew_check
from src.store import Store


def synthetic_history(shift, shock=False):
    rng = np.random.default_rng(630)
    sessions = calendars.get_calendar("XNYS").sessions_in_range("2024-01-02", "2025-05-01")
    close, bars = 100, []
    signals = rng.choice([-1, 1], size=len(sessions))
    for i, session in enumerate(sessions):
        open_price = close
        if i:
            amplitude = .05 if shock and i > 140 else .01
            close *= 1 + amplitude * signals[i - 1] * (-1 if shift and i > 165 else 1)
        bars.append({"date": session.strftime("%Y-%m-%d"), "open": open_price, "close": close,
                     "high": max(open_price, close) * 1.001, "low": min(open_price, close) * .999,
                     "volume": int(100000 if signals[i] > 0 else 1000)})
    return bars


def test_real_candidate_lifecycle(tmp_path, monkeypatch):
    for name, shift in (("promoted", True), ("rejected", False)):
        root = tmp_path / name
        registry = Registry(root)
        store = Store(root, "001", "mock")
        tracking = f"sqlite:///{root / 'mlflow.db'}"
        bars = synthetic_history(shift)
        initial_bars = bars[:165]
        train = labeled(features(initial_bars))
        incumbent = registry.register(fit("logistic", train), "logistic", train, {"validation": {"brier": .05}},
                                      initial_bars, tracking, "fixture-initial")
        registry.promote(incumbent)
        # Systematic overprediction on matured outcomes forces an actionable episode.
        store.put("matured", {str(i): {"truth": 0, "probability": .93, "target_date": row["date"],
                                      "model_version": incumbent["model_version"]}
                              for i, row in enumerate(bars[165:177])})
        policy = Policy(store, registry, tracking)
        visible = bars[:177]
        store.put("history", visible)
        assert policy.observe("ev-1", visible, features(visible), incumbent)
        assert policy.observe("ev-1", visible, features(visible), incumbent)
        policy.work_once()
        jobs = store.get("training_jobs")
        assert len(jobs) == 1 and jobs[0]["state"] == "BLOCKED"
        store.put("history", bars)
        if shift:
            original = registry.promote

            def commit_then_interrupt(manifest):
                original(manifest)
                raise SystemExit("simulated process interruption")

            with monkeypatch.context() as patch:
                patch.setattr(registry, "promote", commit_then_interrupt)
                with pytest.raises(SystemExit):
                    policy.work_once()
            assert store.get("training_jobs")[0]["state"] == "PROMOTING"
            policy = Policy(Store(root, "001", "mock"), Registry(root), tracking)
        policy.work_once()
        assert store.get("training_jobs")[0]["state"] == name.upper()
        current, _ = registry.serving()
        if shift:
            assert current["model_sha256"] != incumbent["model_sha256"]
            (root / current["model_path"]).write_bytes(b"corrupted")
            assert registry.serving()[0]["model_sha256"] == incumbent["model_sha256"]
        else:
            assert current["model_sha256"] == incumbent["model_sha256"]
        trace = [json.loads(line) for line in (root / "agent_events.jsonl").read_text().splitlines()]
        assert any(row["action"] == "QUALITY_CHECK" and row["outcome"] == ("PASS" if shift else "FAIL") for row in trace)
        assert sum(row["action"] == "PROMOTE" for row in trace) == int(shift)


@pytest.mark.parametrize("after_commit", [False, True])
def test_drift_trigger_is_durable_with_its_job(tmp_path, monkeypatch, after_commit):
    store = Store(tmp_path, "001", "demo")
    policy = Policy(store, None, "")
    bars = synthetic_history(False, shock=True)
    frame = features(bars)
    manifest = {"drift_reference": {"return1": [0.] * 100}}

    def interrupt(*args, **kwargs):
        raise SystemExit("interrupted process")

    with monkeypatch.context() as patch:
        if after_commit:
            patch.setattr(store, "export", interrupt)
        else:
            original = Store.event.__get__(store)

            def interrupt_request(event_id, action, *args, **kwargs):
                if action == "RETRAIN_REQUESTED":
                    interrupt()
                return original(event_id, action, *args, **kwargs)

            patch.setattr(store, "event", interrupt_request)
        with pytest.raises(SystemExit):
            policy.observe("evt", bars, frame, manifest)

    store = Store(tmp_path, "001", "demo")
    before = store.pending("evidence")
    assert len(before) == (2 if after_commit else 0)
    Policy(store, None, "").observe("evt", bars, frame, manifest)
    jobs = store.get("training_jobs")
    assert len(jobs) == 1
    payloads = [json.loads(row["payload"]) for row in store.pending("evidence")]
    actionable = [p for p in payloads if p["action"] == "DRIFT_CHECK" and p["details"]["actionable"]]
    requests = [p for p in payloads if p["action"] == "RETRAIN_REQUESTED"]
    assert len(actionable) == len(requests) == 1
    assert actionable[0]["evidence_id"] == requests[0]["details"]["trigger_evidence_id"] == jobs[0]["trigger_evidence_id"]
    if after_commit:
        assert before[0]["payload"] == store.item("evidence", before[0]["id"])["payload"]


def test_volume_skew_uses_fitting_history_and_detects_tail():
    bars = synthetic_history(False)
    cutoff = bars[164]["date"]
    stable = features(bars[:165])
    ref = labeled(stable)["volume"].tail(250).tolist()
    assert not volume_skew_check(stable, {"volume": ref}, cutoff)["detected"]

    shifted = [dict(bar) for bar in bars[:177]]
    shifted[-1]["volume"] *= 100_000
    result = volume_skew_check(features(shifted), {}, cutoff)
    assert result["detected"] and result["observed"] > result["reference_high"]
    assert result["reference_rows"] == len(ref) and result["reference_source"] == "historical_cutoff"
    assert not volume_skew_check(features(shifted[-20:]), {"volume": ref}, cutoff)



def test_bad_snapshot_holds_pending_promotion(tmp_path, monkeypatch):
    store = Store(tmp_path, "001", "demo")
    registry = Registry(tmp_path)
    policy = Policy(store, registry, "")
    job = {"event_id": "skewed", "trigger_evidence_id": "volume-alert", "state": "PROMOTING",
           "candidate": {"model_version": "candidate"}}
    store.put("training_jobs", [job])
    store.put("market_snapshot", {"quality": "INVALID"})

    def cannot_promote(_):
        pytest.fail("a candidate must not replace the incumbent while data quality is compromised")

    monkeypatch.setattr(registry, "promote", cannot_promote)
    policy.work_once()
    policy.finish_promotion(job)
    assert store.get("training_jobs")[0]["state"] == "PROMOTING"
