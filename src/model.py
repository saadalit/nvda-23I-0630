"""Causal features, chronological evaluation, and a verified local registry."""

import argparse
import io
import json
import os
import tempfile
from pathlib import Path

import joblib
import mlflow
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, brier_score_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from src.data import calendar_for, canonical_hash, compact, digest, read_csv

FEATURES = ("return1", "return5", "range", "volatility", "relative_volume")
FAMILIES = ("logistic", "tree")
SEED = 630


def features(bars):
    frame = pd.DataFrame(bars)
    first, last = frame.date.iloc[0], frame.date.iloc[-1]
    calendar = calendar_for(first, last)
    sessions = calendar.sessions_in_range(first, last).strftime("%Y-%m-%d")
    frame = frame.set_index("date").reindex(sessions)
    close = frame.close
    returns = close.pct_change(fill_method=None)
    log_volume = np.log1p(frame.volume)
    frame["return1"] = returns
    frame["return5"] = close.div(close.shift(5)).sub(1)
    frame["range"] = (frame.high - frame.low) / close
    frame["volatility"] = returns.rolling(10).std()
    frame["relative_volume"] = log_volume - log_volume.rolling(10).mean()
    next_close = close.shift(-1)
    frame["label"] = np.where(close.notna() & next_close.notna(), (next_close > close).astype(int), np.nan)
    frame["label_date"] = frame.index.to_series().shift(-1)
    return frame


def labeled(frame):
    return frame.dropna(subset=[*FEATURES, "label"])


def estimator(family):
    if family == "tree":
        return HistGradientBoostingClassifier(max_iter=50, max_leaf_nodes=7, l2_regularization=10, random_state=SEED)
    return make_pipeline(StandardScaler(), LogisticRegression(C=0.15, random_state=SEED))


@threadpool_limits.wrap(limits=1)
def fit(family, frame):
    return estimator(family).fit(frame[list(FEATURES)], frame.label.astype(int))


@threadpool_limits.wrap(limits=1)
def probabilities(model, frame):
    return model.predict_proba(frame[list(FEATURES)])[:, list(model.classes_).index(1)]


def metrics(y, p):
    classes = np.unique(y)
    return {"brier": float(brier_score_loss(y, p)), "accuracy": float(accuracy_score(y, p > 0.5)),
            "balanced_accuracy": float(balanced_accuracy_score(y, p > 0.5)) if len(classes) == 2 else None,
            "n": len(y)}


def evaluate(frame):
    eligible = labeled(frame)
    if len(eligible) < 100 or eligible.label.nunique() != 2:
        raise ValueError("need at least 100 labeled rows and both classes")
    cuts = [int(len(eligible) * portion) for portion in (.5, .65, .8)]
    baseline = frame.label.shift(1).dropna().rolling(60, min_periods=1).mean().reindex(frame.index).ffill().clip(.05, .95)
    fold_scores = {family: [] for family in FAMILIES}
    for start, end in zip(cuts, cuts[1:]):
        validation = eligible.iloc[start:end]
        train = eligible[eligible.label_date < validation.index[0]]
        for family in FAMILIES:
            p = probabilities(fit(family, train), validation)
            fold_scores[family].append(metrics(validation.label, p)["brier"])
    selection = {name: float(np.mean(scores)) for name, scores in fold_scores.items()}
    family = min(selection, key=selection.get)
    holdout = eligible.iloc[cuts[-1]:]
    train = eligible[eligible.label_date < holdout.index[0]]
    validation = metrics(holdout.label, probabilities(fit(family, train), holdout))
    baseline_metrics = metrics(holdout.label, baseline.loc[holdout.index].to_numpy())
    return family, {"selection_brier": selection, "validation": validation, "baseline": baseline_metrics,
                    "holdout_start": holdout.index[0], "holdout_end": holdout.index[-1],
                    "coverage": len(holdout) / len(frame.loc[holdout.index[0]:holdout.index[-1]])}


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
        temp = stream.name
    os.replace(temp, path)


class Registry:
    def __init__(self, root):
        self.root = Path(root)
        self.pointer = self.root / "serving.json"

    def load(self, manifest):
        data = (self.root / manifest["model_path"]).read_bytes()
        if digest(data) != manifest["model_sha256"]:
            raise ValueError("model artifact hash mismatch")
        return joblib.load(io.BytesIO(data))

    def serving(self):
        try:
            pointers = json.loads(self.pointer.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None, None
        for manifest in (pointers.get("active"), pointers.get("previous")):
            if manifest:
                try:
                    return manifest, self.load(manifest)
                except Exception:
                    continue
        return None, None

    def promote(self, manifest):
        self.load(manifest)
        previous, _ = self.serving()
        if previous and previous["model_version"] == manifest["model_version"]:
            return
        atomic_write(self.pointer, compact({"active": manifest, "previous": previous}).encode())

    def register(self, model, family, train, validation, bars, tracking_uri, revision):
        stream = io.BytesIO()
        joblib.dump(model, stream)
        content = stream.getvalue()
        sha = digest(content)
        version = f"nvda-{train.label_date.max()}-{sha[:12]}"
        path = f"models/{version}.joblib"
        atomic_write(self.root / path, content)
        mlflow.set_tracking_uri(tracking_uri)
        if tracking_uri.startswith("sqlite:") and mlflow.get_experiment_by_name("nvda-direction") is None:
            mlflow.create_experiment("nvda-direction", artifact_location=(self.root / "mlflow-artifacts").resolve().as_uri())
        mlflow.set_experiment("nvda-direction")
        with mlflow.start_run(run_name=version) as run:
            manifest = {"model_version": version, "model_sha256": sha, "model_path": path,
                        "trained_through": train.label_date.max(), "data_sha256": canonical_hash(bars),
                        "dvc_revision": revision, "mlflow_run_id": run.info.run_id, "family": family,
                        "validation_metrics": validation,
                        "drift_reference": {feature: train[feature].tail(250).tolist() for feature in (*FEATURES, "volume")}}
            mlflow.log_params({"family": family, "seed": SEED, "features": ",".join(FEATURES),
                               "rows": len(train), "data_sha256": manifest["data_sha256"],
                               "dvc_revision": revision, "trained_through": manifest["trained_through"],
                               "code_revision": os.environ.get("CODE_REVISION", "working-tree"),
                               **{k: v for k, v in estimator(family).get_params().items()
                                  if k in ("logisticregression__C", "max_iter", "max_leaf_nodes", "l2_regularization")}})
            mlflow.log_metrics({k: v for k, v in validation["validation"].items() if v is not None})
            mlflow.log_artifact(str(self.root / path))
            mlflow.log_dict(manifest, "manifest.json")
        reloaded = self.load(manifest)
        if not np.array_equal(probabilities(reloaded, train.tail(5)), probabilities(model, train.tail(5))):
            raise ValueError("serialized model prediction mismatch")
        atomic_write(self.root / f"models/{version}.json", compact(manifest).encode())
        return manifest


def train_initial(registry, bars, tracking_uri, revision):
    frame = features(bars)
    family, validation = evaluate(frame)
    train = labeled(frame)
    manifest = registry.register(fit(family, train), family, train, validation, bars, tracking_uri, revision)
    registry.promote(manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default=os.getenv("DATASET_PATH", "data/nvda.csv"))
    parser.add_argument("--evidence", default=os.getenv("EVIDENCE_PATH", "evidence/runtime"))
    parser.add_argument("--revision", default=os.getenv("DVC_REVISION"))
    args = parser.parse_args()
    evidence = Path(args.evidence)
    evidence.mkdir(parents=True, exist_ok=True)
    tracking = os.getenv("MLFLOW_TRACKING_URI", f"sqlite:///{(evidence / 'mlflow.db').resolve()}")
    registry = Registry(evidence)
    from src.replay import Config

    config = Config.load()
    if config.mode == "replay":
        from src.store import Store

        store = Store(evidence, config.roll_no, config.session)
        if not config.session:
            binding = store.get("market_session_binding", {})
            if binding.get("url") != config.url:
                parser.error("no session has been discovered for MARKET_API_URL")
            store.bind_market_session(config.url, binding["session_id"])
        bars = store.get("history")
        if not bars:
            parser.error("no validated replay history has been observed")
        frame = features(bars)
        family, validation = evaluate(frame)
        train = labeled(frame)
        manifest = registry.register(fit(family, train), family, train, validation, bars, tracking,
                                     f"replay:{canonical_hash(bars)}")
    else:
        pointer = Path(args.dataset + ".dvc")
        revision = args.revision or (f"dvc:{digest(pointer.read_bytes())}" if pointer.is_file() else "external-local")
        manifest = train_initial(registry, read_csv(args.dataset), tracking, revision)
    print(compact({key: value for key, value in manifest.items() if key != "drift_reference"}))


if __name__ == "__main__":
    main()
