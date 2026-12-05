"""Exercise real model training and subsequent serving through the replay protocol."""

import json
from threading import Event, Thread
from time import monotonic, sleep, time

from src.model import features, fit, labeled
from src.policy import Policy
from tests.test_policy import synthetic_history
from tests.test_replay import Replay, listener, stamp


def wait_state(store, state, timeout=20):
    end = monotonic() + timeout
    while monotonic() < end:
        jobs = store.get("training_jobs", [])
        if jobs and jobs[0]["state"] == state:
            return jobs[0]
        if jobs and jobs[0]["state"] in ("FAILED", "REJECTED") and jobs[0]["state"] != state:
            raise AssertionError(f"unexpected lifecycle state: {jobs[0]['state']}")
        sleep(.05)
    raise AssertionError(f"training did not reach {state}")


def release(mock, bars, position):
    mock.event.update(event_id=f"ev-{position}", as_of=bars[position]["date"], next_session=bars[position + 1]["date"],
                      deadline_utc=stamp(time() + 90))
    mock.bars = bars[:position + 1]


def test_listener_drives_retraining_and_uses_promoted_model(tmp_path):
    initial = synthetic_history(False)[:165]
    shifted = synthetic_history(True, shock=True)
    fake = Replay()
    fake.lose_response = False
    agent = listener(tmp_path, fake)
    tracking = f"sqlite:///{tmp_path / 'mlflow.db'}"
    train = labeled(features(initial))
    incumbent = agent.registry.register(fit("logistic", train), "logistic", train, {"validation": {"brier": .08}},
                                        initial, tracking, "fixture-initial")
    agent.registry.promote(incumbent)
    agent.policy = Policy(agent.store, agent.registry, tracking)
    stop = Event()
    worker = Thread(target=agent.policy.run, args=(stop,), daemon=True)
    worker.start()
    try:
        release(fake, shifted, 176)
        agent.step()
        job = wait_state(agent.store, "BLOCKED")
        first = json.loads(fake.predictions["ev-176"])
        assert first["status"] == "PREDICTED"
        assert first["drift_detected"] and first["model_sha256"] == incumbent["model_sha256"]

        later = len(shifted) - 3
        release(fake, shifted, later)
        agent.step()
        promotion = wait_state(agent.store, "PROMOTED")
        assert promotion["trigger_evidence_id"] == job["trigger_evidence_id"]
        assert promotion["candidate"]["mlflow_run_id"] != incumbent["mlflow_run_id"]
        release(fake, shifted, later + 1)
        agent.step()
        newest = json.loads(fake.predictions[f"ev-{later + 1}"])
        assert newest["status"] == "PREDICTED"
        assert newest["model_sha256"] == promotion["candidate"]["model_sha256"]
        assert newest["trained_through"] <= newest["as_of"]
        for item in agent.store.pending("evidence"):
            agent.send(item)
        trace = [json.loads(row) for row in fake.evidence.values()]
        delivered = [row for row in trace if row["action"] == "PROMOTE"]
        assert len(delivered) == 1 and delivered[0]["event_id"] == "ev-176"
        assert delivered[0]["details"]["new_model_sha256"] == newest["model_sha256"]
    finally:
        stop.set()
        worker.join(timeout=10)
