"""Check the real Prometheus target and execute the provisioned Grafana queries."""

import base64
import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

PROMETHEUS = "http://127.0.0.1:19090"
GRAFANA = "http://127.0.0.1:13000"


def request(url, headers=None):
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}), timeout=10) as response:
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
    credential = base64.b64encode(f"admin:{grafana_password()}".encode()).decode()
    headers = {"Authorization": f"Basic {credential}"}
    target = next(row for row in request(PROMETHEUS + "/api/v1/targets")["data"]["activeTargets"]
                  if row["labels"].get("job") == "nvda")
    assert target["health"] == "up"
    dashboard = request(GRAFANA + "/api/dashboards/uid/nvda-market", headers)["dashboard"]
    base = GRAFANA + "/api/datasources/proxy/uid/prometheus"
    panels = []
    for panel in dashboard["panels"]:
        matches = query(base, panel["targets"][0]["expr"], headers)
        panels.append({"title": panel["title"], "matched_series": len(matches)})
    decisions = {row["metric"]["status"]: int(float(row["value"][1]))
                 for row in query(base, "nvda_predictions_total", headers)}
    assert decisions.keys() == {"PREDICTED", "ABSTAINED"}
    assert all(value >= 1 for value in decisions.values()), "run the replay checks before verifying activity"
    batches = {row["metric"]["integration"]: row["value"][1]
               for row in query(PROMETHEUS, 'alertmanager_notification_requests_total{integration="slack"}')}
    result = {"observed_at_unix": int(time.time()), "prometheus_target": target["health"],
              "grafana_dashboard": dashboard["uid"], "grafana_panels": panels,
              "accepted_decisions": decisions, "slack_notification_counters": batches}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
