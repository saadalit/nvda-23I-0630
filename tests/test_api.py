from fastapi.testclient import TestClient

from src.app import make_app
from src.replay import Config


def test_offline_inspection_contract(tmp_path, monkeypatch):
    def cannot_connect(*args, **kwargs):
        raise AssertionError("offline may not start an instructor listener")

    monkeypatch.setattr("src.app.Listener", cannot_connect)
    config = Config("001", "offline", tmp_path / "missing.csv", tmp_path, "", "", "", 5, 750)
    with TestClient(make_app(config)) as client:
        assert client.get("/health").json() == {"status": "ok", "roll_no": "001"}
        ready = client.get("/ready")
        assert ready.status_code == 503 and ready.json() == {"ready": False, "model_version": None}
        assert client.get("/prediction/latest").status_code == 404
        state = client.get("/agent/status").json()
        assert set(state) == {"roll_no", "last_event_id", "state", "last_action", "model_version",
                              "drift_detected", "last_receipt_id"}
        assert state["state"] == "OFFLINE"
        metrics = client.get("/metrics").text
        for name in ("nvda_predictions_total", "nvda_data_validation_failures_total", "nvda_drift_detected",
                     "nvda_model_retrains_total", "nvda_prediction_latency_seconds", "nvda_submission_failures_total"):
            assert f"# TYPE {name} " in metrics
