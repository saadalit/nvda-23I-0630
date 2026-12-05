import json

import exchange_calendars as calendars
import numpy as np
import pytest

from src.model import Registry, features, fit, labeled
from src.policy import Policy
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
