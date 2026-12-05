"""Local inspection API and single process startup."""

import json
import logging
import os
from collections import Counter
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Thread

from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, generate_latest
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily, HistogramMetricFamily

from src.data import digest, read_csv
from src.model import Registry, train_initial
from src.policy import Policy
from src.replay import Config, Listener
from src.store import Store

LOG = logging.getLogger(__name__)
DRIFT_ASSESSMENT = {"CLEAR": 0, "DETECTED": 1, "UNASSESSABLE": 2}


class Metrics:
    def __init__(self, store):
        self.store = store

    def collect(self):
        with self.store.connect() as db:
            accepted = Counter(payload["status"] for payload in self.store.accepted_predictions())
            checks = Counter()
            assessment = DRIFT_ASSESSMENT["UNASSESSABLE"]
            volume_skew = {}
            for row in db.execute("SELECT value FROM trace ORDER BY seq"):
                record = json.loads(row[0])
                if (record["roll_no"], record["session_id"]) != self.store.identity:
                    continue
                action, outcome = record["action"], record["outcome"]
                checks[action, outcome] += 1
                if action == "DRIFT_CHECK":
                    assessment = DRIFT_ASSESSMENT.get(outcome, DRIFT_ASSESSMENT["UNASSESSABLE"])
                    volume_skew = record["details"].get("volume_skew", {})
            failures = sum(1 for row in db.execute("SELECT payload FROM attempts WHERE kind='prediction' AND error IS NOT NULL")
                           if ((payload := json.loads(row[0]))["roll_no"], payload["session_id"]) == self.store.identity)
            latencies = [row[0] for row in db.execute(
                "SELECT latency FROM outbound WHERE kind='prediction' AND roll=? AND session=? AND latency IS NOT NULL",
                self.store.identity)]
        predictions = CounterMetricFamily("nvda_predictions", "Accepted predictions by status", labels=["status"])
        for status in ("PREDICTED", "ABSTAINED"):
            predictions.add_metric([status], accepted[status])
        yield predictions
        yield CounterMetricFamily("nvda_data_validation_failures", "Rejected snapshots", value=checks["VALIDATE", "INVALID"])
        yield GaugeMetricFamily("nvda_drift_detected", "Last assessed event drift status",
                                value=int(self.store.get("drift_detected", False)))
        yield GaugeMetricFamily("nvda_drift_assessment", "Latest drift assessment: 0 clear, 1 flagged, 2 unassessed",
                                value=assessment)
        if volume_skew:
            shape = GaugeMetricFamily("nvda_volume_skewness", "Adjusted skewness of valid volume windows",
                                      labels=["statistic"])
            for name in ("observed", "reference_median", "reference_low", "reference_high"):
                shape.add_metric([name], volume_skew[name])
            yield shape
        retrains = CounterMetricFamily("nvda_model_retrains", "Retraining outcomes", labels=["outcome"])
        for label, key in (("promoted", ("PROMOTE", "SERVING")), ("rejected", ("REJECT", "REJECTED")),
                           ("failed", ("TRAIN", "FAILED"))):
            retrains.add_metric([label], checks[key])
        yield retrains
        histogram = HistogramMetricFamily("nvda_prediction_latency_seconds", "First attempt processing duration")
        bounds = (.01, .05, .1, .25, .5, 1, 2.5, 5, 10, 30, 90)
        histogram.add_metric([], [(str(b), sum(v <= b for v in latencies)) for b in bounds] + [("+Inf", len(latencies))],
                             sum(latencies))
        yield histogram
        yield CounterMetricFamily("nvda_submission_failures", "Failed prediction requests", value=failures)
        matured = list(self.store.get("matured", {}).values())
        yield GaugeMetricFamily("nvda_matured_predictions", "Predictions with valid matured outcomes", value=len(matured))
        if matured:
            yield GaugeMetricFamily("nvda_matured_brier", "Brier loss on matured outcomes",
                                    value=sum((r["probability"] - r["truth"]) ** 2 for r in matured) / len(matured))


def make_app(config=None):
    @asynccontextmanager
    async def lifespan(app):
        settings = config or Config.load()
        store = Store(settings.evidence, settings.roll_no, settings.session if settings.mode == "replay" else "")
        registry = Registry(settings.evidence)
        metrics = CollectorRegistry()
        metrics.register(Metrics(store))
        app.state.settings, app.state.store, app.state.registry, app.state.metrics = settings, store, registry, metrics
        listener = None
        thread = None
        worker = None
        tracking = os.getenv("MLFLOW_TRACKING_URI", f"sqlite:///{(settings.evidence / 'mlflow.db').resolve()}")

        def bootstrap():
            try:
                bars = read_csv(settings.dataset)
                if registry.serving()[0] is None:
                    pointer = Path(str(settings.dataset) + ".dvc")
                    revision = f"dvc:{digest(pointer.read_bytes())}" if pointer.exists() else "external-local"
                    manifest = train_initial(registry, bars, tracking, revision)
                    store.event(None, "TRAIN", "COMPLETED", manifest["model_version"],
                                {"data_sha256": manifest["data_sha256"], "label_cutoff": manifest["trained_through"]})
            except Exception as error:
                LOG.error("Model bootstrap failed: %s", type(error).__name__)
                store.event(None, "ERROR", "BOOTSTRAP_FAILED", details={"error": type(error).__name__})

        bootstrap_thread = Thread(target=bootstrap, daemon=True)
        if registry.serving()[0] is None:
            bootstrap_thread.start()
        if settings.mode == "replay":
            history = read_csv(settings.dataset) if settings.dataset.exists() else []
            policy = Policy(store, registry, tracking)
            listener = Listener(settings, store, registry, history, policy)
            worker = Thread(target=policy.run, args=(listener.stop,), daemon=True)
            worker.start()
            thread = Thread(target=listener.run, daemon=True)
            thread.start()
        try:
            yield
        finally:
            if listener:
                listener.stop.set()
                thread.join(timeout=12)
                worker.join(timeout=8)

    app = FastAPI(title="NVDA Market Intelligence", lifespan=lifespan)

    @app.get("/health")
    def health():
        return {"status": "ok", "roll_no": app.state.settings.roll_no}

    @app.get("/ready")
    def ready(response: Response):
        manifest, _ = app.state.registry.serving()
        response.status_code = 200 if manifest else 503
        return {"ready": bool(manifest), "model_version": manifest["model_version"] if manifest else None}

    @app.get("/model/lineage")
    def lineage():
        manifest, _ = app.state.registry.serving()
        if manifest is None:
            raise HTTPException(503, "no verified serving model")
        fields = ("model_version", "model_sha256", "model_path", "mlflow_run_id",
                  "trained_through", "data_sha256", "dvc_revision")
        return {key: manifest[key] for key in fields}

    @app.get("/prediction/latest")
    def latest():
        value = app.state.store.latest()
        if value is None:
            raise HTTPException(404, "no prediction attempted")
        return value

    @app.get("/agent/status")
    def status():
        store = app.state.store
        manifest, _ = app.state.registry.serving()
        return {"roll_no": app.state.settings.roll_no, "last_event_id": store.get("last_event_id"),
                "state": store.get("state", "OFFLINE" if app.state.settings.mode == "offline" else "STARTING"),
                "last_action": store.get("last_action"), "model_version": manifest["model_version"] if manifest else None,
                "drift_detected": store.get("drift_detected", False), "last_receipt_id": store.get("last_receipt_id")}

    @app.get("/market/status")
    def market_status():
        store = app.state.store
        snapshot = store.get("market_snapshot")
        return {"mode": app.state.settings.mode, "session": store.get("market_session"),
                "snapshot": snapshot, "adaptation_paused": bool(snapshot and snapshot["quality"] != "VALID")}

    @app.get("/metrics")
    def metrics():
        return Response(content=generate_latest(app.state.metrics), media_type=CONTENT_TYPE_LATEST)

    return app


app = make_app()
