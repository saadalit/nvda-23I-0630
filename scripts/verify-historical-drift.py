"""Replay real historical NVDA windows through the operational policy."""

import argparse
import json
from pathlib import Path

from src.data import read_csv
from src.model import features, train_initial
from src.policy import distribution_check, Policy
from tests.test_lifecycle_replay import release
from tests.test_replay import Replay, listener


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args()
    args.run_dir.mkdir(parents=True, exist_ok=False)
    initial = read_csv("data/nvda-initial.csv")
    full = read_csv("data/nvda.csv")
    assert full[:len(initial)] == initial, "the initial snapshot must be a prefix"
    mock = Replay()
    mock.lose_response = False
    agent = listener(args.run_dir, mock)
    tracking = f"sqlite:///{(args.run_dir / 'mlflow.db').resolve()}"
    champion = train_initial(agent.registry, initial, tracking, "dvc:initial-1000")
    agent.policy = Policy(agent.store, agent.registry, tracking)

    # These feature windows use completed bars only. Labels are subsequently obtained via releases.
    frame = features(full)
    reference = champion["drift_reference"]
    positions = range(len(initial), len(full) - 2)
    results = {pos: distribution_check(frame.loc[:full[pos]["date"]], reference) for pos in positions}
    flagged = [pos for pos, (value, _) in results.items() if value]
    selected = []
    if flagged:
        first = flagged[0]
        selected = [first, min(first + 18, len(full) - 3), len(full) - 2]
    else:
        selected = [len(initial), len(full) - 2]
    for position in dict.fromkeys(selected):
        release(mock, full, position)
        agent.step()
        agent.policy.work_once()
    for item in agent.store.pending("evidence"):
        agent.send(item)
    trace = [json.loads(line) for line in (args.run_dir / "agent_events.jsonl").read_text().splitlines()]
    phases = [{"event_id": row["event_id"], "action": row["action"], "outcome": row["outcome"],
               "model_version": row["model_version"], "details": row["details"]}
              for row in trace if row["action"] in ("DRIFT_CHECK", "RETRAIN_REQUESTED", "TRAIN", "QUALITY_CHECK",
                                                   "PROMOTE", "REJECT")]
    report = {"source": "supplied historical NVDA DVC snapshots", "initial_cutoff": champion["trained_through"],
              "windows_observed": len(results), "windows_flagged": len(flagged),
              "first_flagged_date": full[flagged[0]]["date"] if flagged else None,
              "initial_model_version": champion["model_version"], "initial_mlflow_run": champion["mlflow_run_id"],
              "released": [full[pos]["date"] for pos in dict.fromkeys(selected)],
              "attempted": len(mock.predictions), "operational_evidence_receipts": len(mock.evidence), "lifecycle": phases}
    (args.run_dir / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "lifecycle"}))


if __name__ == "__main__":
    main()
