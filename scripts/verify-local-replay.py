"""Drive the local mock's stages and verify the application and optional Slack delivery."""

import argparse
import json
import time
import urllib.request
from pathlib import Path


def get(port, path, post=False):
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method="POST" if post else "GET")
    with urllib.request.urlopen(request, timeout=5) as response:
        raw = response.read().decode()
        return json.loads(raw) if "application/json" in response.headers.get("content-type", "") else raw


def until(check, seconds=60):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            result = check()
            if result:
                return result
        except OSError:
            pass
        time.sleep(1)
    raise RuntimeError("verification condition timed out")


def receipts():
    return get(18081, "/fixture/receipts")


def slack():
    metrics = get(19093, "/metrics")
    totals = {}
    for line in metrics.splitlines():
        if 'integration="slack"' not in line or line.startswith("#"):
            continue
        name, value = line.rsplit(" ", 1)
        prefix = name.partition("{")[0]
        totals[prefix] = totals.get(prefix, 0) + int(float(value))
    return {key: totals.get(key, 0) for key in
            ("alertmanager_notification_requests_total", "alertmanager_notification_requests_failed_total")}


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--slack", action="store_true")
    args.add_argument("--output", default="reports/nvda-local-replay.json")
    options = args.parse_args()
    ready = until(lambda: get(8000, "/ready").get("ready"))
    assert ready and get(8000, "/health") == {"status": "ok", "roll_no": "23I-0630"}
    until(lambda: 'nvda_data_validation_failures_total' in get(8000, "/metrics"))
    until(lambda: any(target["labels"].get("job") == "nvda" and target["health"] == "up"
                      for target in get(19090, "/api/v1/targets")["data"]["activeTargets"]))
    initial = slack() if options.slack else {}
    get(18081, "/fixture/stage/1", post=True)
    first = until(lambda: next((row for row in receipts()["predictions"] if row["event_id"] == "test-1"), None))
    assert first["status"] == "PREDICTED"
    assert get(8000, "/prediction/latest")["model_sha256"] == first["model_sha256"]
    get(18081, "/fixture/stage/2", post=True)
    second = until(lambda: next((row for row in receipts()["predictions"] if row["event_id"] == "test-2"), None))
    assert second["status"] == "ABSTAINED" and second["reason_code"] == "INVALID_DATA"
    get(18081, "/fixture/stage/4", post=True)
    until(lambda: get(8000, "/agent/status")["state"] == "FINISHED")
    until(lambda: "nvda_matured_predictions 1.0" in get(8000, "/metrics"))
    events = until(lambda: [row for row in receipts()["agent-events"] if row["action"] == "DRIFT_CHECK"])
    report = {"predictions_accepted": [first["status"], second["status"]], "drift_checks": len(events),
              "final_labels_matured": 1, "model_version": first["model_version"],
              "model_sha256": first["model_sha256"], "status": "PASS"}
    if options.slack:
        request = "alertmanager_notification_requests_total"
        failure = "alertmanager_notification_requests_failed_total"
        def delivered():
            sample = slack()
            return sample if sample[request] - initial[request] >= 2 else None
        final = until(delivered, 100)
        assert final[failure] == initial[failure]
        report["slack"] = {"completed_requests": final[request] - initial[request], "failed_requests": 0,
                           "route": "Prometheus rule → Alertmanager → approved Slack webhook",
                           "alert": "NVDASlackDeliveryTest"}
    path = Path(options.output)
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
