"""Reproduce model and adaptation comparisons on the initial DVC snapshot."""

import argparse
import json
from pathlib import Path

import mlflow
import numpy as np

from src.data import canonical_hash, read_csv
from src.model import FAMILIES, FEATURES, features, fit, labeled, metrics, probabilities
from src.policy import RECENT, TRAIN_MIN, TRAIN_WINDOW, VALIDATION_MIN, IMPROVEMENT, distribution_check
from tests.test_policy import synthetic_history


def report(frame, p, baseline, calendar):
    y = frame.label.to_numpy()
    buckets = []
    for low in np.arange(0, 1, .2):
        interval = (p >= low) & ((p < low + .2) | ((p == 1) & (low >= .8)))
        if interval.any():
            buckets.append({"lower": float(low), "n": int(interval.sum()), "mean_probability": float(p[interval].mean()),
                            "observed_up": float(y[interval].mean())})
    return metrics(y, p) | {
        "start": frame.index[0], "end": frame.index[-1], "up_fraction": float(y.mean()),
        "coverage": len(frame) / len(calendar.loc[frame.index[0]:frame.index[-1]]),
        "paired_brier_delta": float(np.mean((y - p) ** 2 - (y - baseline) ** 2)), "calibration": buckets,
    }


def gate_study(data):
    split = len(data) // 2
    incumbent = fit("tree", data[data.label_date < data.index[split]])
    records = []
    for index in range(split, len(data) - 2 * VALIDATION_MIN, 25):
        validation = data.iloc[index:index + VALIDATION_MIN]
        subsequent = data.iloc[index + VALIDATION_MIN:index + 2 * VALIDATION_MIN]
        train = data[data.label_date < validation.index[0]].tail(TRAIN_WINDOW)
        if len(train) < TRAIN_MIN or train.label.nunique() < 2 or validation.label.nunique() < 2:
            records.append({"start": validation.index[0], "decision": "BLOCKED"})
            continue
        candidate = fit("tree", train)
        def delta(window):
            current = metrics(window.label, probabilities(incumbent, window))["brier"]
            challenger = metrics(window.label, probabilities(candidate, window))["brier"]
            return challenger - current

        margin = delta(validation)
        records.append({"start": validation.index[0], "decision": "PASS" if margin <= -IMPROVEMENT else "REJECT",
                        "gate_brier_delta": margin, "subsequent_brier_delta": delta(subsequent)})
    return records


def drift_study(frame):
    reference_end = 400
    valid = frame.dropna(subset=list(FEATURES))
    reference = {key: valid[key].iloc[:reference_end].tail(250).tolist() for key in FEATURES}
    flagged = [distribution_check(valid.iloc[:end], reference)[0] for end in range(reference_end + RECENT, len(valid) + 1)]
    episodes = sum(current and not previous for previous, current in zip([False, *flagged], flagged))
    bars = synthetic_history(False, shock=True)
    shock = 141
    controlled = features(bars).dropna(subset=list(FEATURES))
    control_ref = {key: controlled.loc[:bars[shock - 1]["date"], key].tolist() for key in FEATURES}
    first = next((i for i in range(shock, len(bars))
                  if distribution_check(controlled.loc[:bars[i]["date"]], control_ref)[0]), None)
    return {"real_development_windows": len(flagged), "flagged_windows": sum(flagged),
            "distinct_episodes": episodes, "controlled_detection_delay_sessions": None if first is None else first - shock}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tracking", required=True)
    parser.add_argument("--dataset", type=Path, default=Path("data/nvda-initial.csv"))
    args = parser.parse_args()
    bars = read_csv(args.dataset)
    frame = features(bars)
    data = labeled(frame)
    baseline = frame.label.shift(1).dropna().rolling(60, min_periods=1).mean().reindex(frame.index).ffill().clip(.05, .95)
    cuts = [int(len(data) * part) for part in (.5, .65, .8, 1)]
    folds = []
    for start, end in zip(cuts, cuts[1:]):
        validation = data.iloc[start:end]
        train = data[data.label_date < validation.index[0]]
        base = baseline.loc[validation.index].to_numpy()
        results = {"baseline": report(validation, base, base, frame)}
        for family in FAMILIES:
            p = probabilities(fit(family, train), validation)
            results[family] = report(validation, p, base, frame)
        folds.append({"train_n": len(train), "train_cutoff": train.label_date.max(), "results": results})
    summary = {"dataset": args.dataset.name, "data_sha256": canonical_hash(bars),
               "dvc_pointer": args.dataset.name + ".dvc", "folds": folds, "gate": gate_study(data),
               "drift": drift_study(frame)}
    mlflow.set_tracking_uri(args.tracking)
    mlflow.set_experiment("nvda-model-sensitivity")
    with mlflow.start_run(run_name="development-folds-and-promotion-gate") as run:
        mlflow.log_params({"snapshot_hash": summary["data_sha256"], "train_window": TRAIN_WINDOW,
                           "gate_minimum_improvement": IMPROVEMENT})
        for index, fold in enumerate(folds, 1):
            for family, result in fold["results"].items():
                mlflow.log_metric(f"{family}_brier", result["brier"], step=index)
        for index, result in enumerate(summary["gate"], 1):
            if "gate_brier_delta" in result:
                mlflow.log_metrics({key: result[key] for key in ("gate_brier_delta", "subsequent_brier_delta")},
                                   step=index)
        summary["mlflow_run_id"] = run.info.run_id
        mlflow.log_dict(summary, "study.json")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
