"""Check the real Prometheus target and execute the provisioned Grafana queries."""

import argparse
import base64
import json
import math
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

PROMETHEUS = "http://127.0.0.1:19090"
GRAFANA = "http://127.0.0.1:13000"


def request(url, headers=None, payload=None):
    headers = dict(headers or {})
    if payload is not None:
        headers["Content-Type"] = "application/json"
    data = json.dumps(payload).encode() if payload is not None else None
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=10) as response:
        return json.load(response)


def query(base, expression, headers=None):
    encoded = urllib.parse.urlencode({"query": expression})
    payload = request(f"{base}/api/v1/query?{encoded}", headers)
    if payload["status"] != "success":
        raise RuntimeError("PromQL query failed")
    return payload["data"]["result"]


def grafana_password():
    if "GRAFANA_PASSWORD" in os.environ:
        return os.environ["GRAFANA_PASSWORD"]
    path = Path(".env")
    return next((line.partition("=")[2] for line in path.read_text(encoding="utf-8").splitlines()
                 if line.startswith("GRAFANA_PASSWORD=")), "admin") if path.exists() else "admin"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-replay", action="store_true", help="Require observed predictions and abstentions")
    args = parser.parse_args()
    credential = base64.b64encode(f"admin:{grafana_password()}".encode()).decode()
    headers = {"Authorization": f"Basic {credential}"}
    scrape = next(row for row in request(PROMETHEUS + "/api/v1/targets")["data"]["activeTargets"]
                  if row["labels"].get("job") == "nvda")
    assert scrape["health"] == "up"
    dashboard = request(GRAFANA + "/api/dashboards/uid/nvda-market", headers)["dashboard"]
    base = GRAFANA + "/api/datasources/proxy/uid/prometheus"
    panels = []
    now = int(time.time() * 1000)
    for panel in dashboard["panels"]:
        targets = [{**target, "intervalMs": 15000, "maxDataPoints": 600} for target in panel["targets"]]
        results = request(GRAFANA + "/api/ds/query", headers, payload={
            "from": str(now - 7_200_000), "to": str(now), "queries": targets,
        })["results"]
        frames = 0
        finite_samples = 0
        for target in targets:
            result = results[target["refId"]]
            if result.get("error") or result.get("status", 200) >= 400:
                raise RuntimeError(f"Grafana query failed for {panel['title']}: {target['refId']}")
            for frame in result.get("frames", []):
                frames += 1
                for field, values in zip(frame["schema"]["fields"], frame["data"]["values"]):
                    if field["type"] == "number":
                        finite_samples += sum(isinstance(value, (int, float)) and math.isfinite(value) for value in values)
        panels.append({"title": panel["title"], "type": panel["type"],
                       "data_frames": frames, "finite_samples": finite_samples})
    decisions = {row["metric"]["status"]: int(float(row["value"][1]))
                 for row in query(base, "nvda_predictions_total", headers)}
    assert decisions.keys() == {"PREDICTED", "ABSTAINED"}
    if args.require_replay:
        assert all(value >= 1 for value in decisions.values()), "run the replay checks before verifying activity"
    assessment = query(base, "nvda_drift_assessment", headers)
    state = {"0": "clear", "1": "flagged", "2": "unassessed"}[assessment[0]["value"][1]]
    batches = {row["metric"]["integration"]: row["value"][1]
               for row in query(PROMETHEUS, 'alertmanager_notification_requests_total{integration="slack"}')}
    result = {"observed_at_unix": int(time.time()), "prometheus_target": scrape["health"],
              "grafana_dashboard": dashboard["uid"], "grafana_panels": panels, "latest_drift_assessment": state,
              "accepted_decisions": decisions, "slack_notification_counters": batches}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
