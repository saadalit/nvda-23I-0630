"""Optional Airflow audit for the running Compose release."""

import csv
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pendulum
from airflow.sdk import dag, task


def http(url, payload=None):
    request = Request(url, data=json.dumps(payload).encode() if payload is not None else None,
                      headers={"Content-Type": "application/json"} if payload is not None else {})
    with urlopen(request, timeout=10) as response:
        if "application/json" in response.headers.get("content-type", ""):
            return json.load(response)
        return response.read().decode()


@dag(schedule=None, start_date=pendulum.datetime(2026, 1, 1, tz="UTC"), catchup=False, max_active_runs=1,
     tags=["nvda", "verification"])
def nvda_release_audit():
    @task
    def verify_snapshots():
        root = Path("/nvda-data")
        result = {}
        for line in (root / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
            expected, location = line.split()
            path = root / Path(location).name
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
            if actual != expected:
                raise ValueError(f"snapshot SHA-256 mismatch for {path.name}")
            with path.open(newline="", encoding="utf-8") as stream:
                rows = csv.DictReader(stream)
                if rows.fieldnames != ["date", "open", "high", "low", "close", "volume"]:
                    raise ValueError(f"unexpected columns in {path.name}")
                result[path.name] = {"sha256": actual, "rows": sum(1 for _ in rows)}
        if not (0 < result["nvda-initial.csv"]["rows"] < result["nvda.csv"]["rows"]):
            raise ValueError("the initial snapshot must contain fewer records")
        return result

    @task
    def verify_service():
        api = os.environ["NVDA_API_URL"]
        health = http(f"{api}/health")
        ready = http(f"{api}/ready")
        status = http(f"{api}/agent/status")
        metrics = http(f"{api}/metrics")
        if (health["status"] != "ok" or not ready["ready"] or not ready["model_version"]
                or ready["model_version"] != status["model_version"]):
            raise ValueError("student API is not serving a verified model")
        if "nvda_predictions_total" not in metrics or "nvda_model_retrains_total" not in metrics:
            raise ValueError("operational counters are missing")
        return ready["model_version"]

    @task
    def verify_mlflow(model_version, snapshots):
        base = os.environ["NVDA_TRACKING_URL"] + "/api/2.0/mlflow"
        experiment = http(base + "/experiments/get-by-name?" + urlencode({"experiment_name": "nvda-direction"}))
        body = {"experiment_ids": [experiment["experiment"]["experiment_id"]], "max_results": 100,
                "filter": f"attributes.run_name = '{model_version}'"}
        result = http(base + "/runs/search", body)
        for run in result.get("runs", []):
            params = {entry["key"]: entry["value"] for entry in run["data"].get("params", [])}
            lineage = {"trained_through", "data_sha256", "dvc_revision"}
            if run["info"]["status"] == "FINISHED" and lineage <= params.keys():
                return {"serving_model": model_version, "run_id": run["info"]["run_id"],
                        "trained_through": params["trained_through"], "snapshots": snapshots}
        raise ValueError("no finished MLflow run matches the serving model and lineage")

    verify_mlflow(verify_service(), verify_snapshots())


nvda_release_audit()
