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


def http(url, payload=None, *, binary=False):
    request = Request(url, data=json.dumps(payload).encode() if payload is not None else None,
                      headers={"Content-Type": "application/json"} if payload is not None else {})
    with urlopen(request, timeout=10) as response:
        if binary:
            return response.read()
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
        registry = Path("/nvda-evidence")
        pointers = json.loads((registry / "serving.json").read_text(encoding="utf-8"))
        serving = next((model for model in (pointers.get("active"), pointers.get("previous"))
                        if model and model["model_version"] == model_version), None)
        if serving is None:
            raise ValueError("serving API and mounted registry disagree")
        run_id = serving["mlflow_run_id"]
        tracking = os.environ["NVDA_TRACKING_URL"]
        result = http(tracking + "/api/2.0/mlflow/runs/get?" + urlencode({"run_id": run_id}))["run"]
        params = {entry["key"]: entry["value"] for entry in result["data"].get("params", [])}
        lineage = ("trained_through", "data_sha256", "dvc_revision")
        if result["info"]["status"] != "FINISHED" or any(params.get(key) != serving[key] for key in lineage):
            raise ValueError("tracking run and serving model lineage disagree")
        uri = result["info"]["artifact_uri"]
        if not uri.startswith("mlflow-artifacts:/"):
            raise ValueError("Expected an artifact URI served by this MLflow instance")
        name = Path(serving["model_path"]).name
        artifact = http(tracking + "/api/2.0/mlflow-artifacts/artifacts/" +
                        uri.removeprefix("mlflow-artifacts:/") + "/" + name, binary=True)
        sha = hashlib.sha256(artifact).hexdigest()
        local_sha = hashlib.sha256((registry / serving["model_path"]).read_bytes()).hexdigest()
        if sha != serving["model_sha256"] or local_sha != sha:
            raise ValueError("Tracking artifact and serving artifact hash disagree")
        return {"serving_model": model_version, "run_id": run_id, "model_sha256": sha,
                "trained_through": params["trained_through"], "snapshots": snapshots}

    verify_mlflow(verify_service(), verify_snapshots())


nvda_release_audit()
