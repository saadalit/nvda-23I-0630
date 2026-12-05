"""Verify and optionally seed the exact archived grading artifact."""

import argparse
import json
import math
from pathlib import Path

from src.data import canonical_hash, digest, read_csv
from src.model import Registry, atomic_write, features, probabilities


def verify(root, dataset, requirements):
    manifest = json.loads((root / "manifest.json").read_text())
    expected = json.loads((root / "verification.json").read_text())
    content = (root / "model.joblib").read_bytes()
    bars = read_csv(dataset)
    if digest(content) != manifest["model_sha256"]:
        raise ValueError("grading artifact SHA-256 mismatch")
    if canonical_hash(bars) != manifest["data_sha256"]:
        raise ValueError("grading dataset SHA-256 mismatch")
    if digest(requirements.read_bytes().replace(b"\r\n", b"\n")) != expected["requirements_sha256"]:
        raise ValueError("grading dependency lock SHA-256 mismatch")
    model = Registry(root).load(manifest | {"model_path": "model.joblib"})
    frame = features(bars).loc[[expected["inference_date"]]]
    probability = float(probabilities(model, frame)[0])
    if not math.isclose(probability, expected["probability_up"], abs_tol=1e-12, rel_tol=0):
        raise ValueError("grading probability fixture mismatch")
    return manifest, content, probability


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=Path("grading"))
    parser.add_argument("--dataset", type=Path, default=Path("data/nvda.csv"))
    parser.add_argument("--requirements", type=Path, default=Path("requirements-app.lock"))
    parser.add_argument("--seed-empty-registry", type=Path)
    args = parser.parse_args()
    manifest, content, probability = verify(args.package, args.dataset, args.requirements)
    if args.seed_empty_registry:
        registry = Registry(args.seed_empty_registry)
        if registry.pointer.exists():
            parser.error("refusing to seed an existing serving registry")
        atomic_write(registry.root / manifest["model_path"], content)
        registry.promote(manifest)
    print(json.dumps({"model_sha256": manifest["model_sha256"], "model_version": manifest["model_version"],
                      "mlflow_run_id": manifest["mlflow_run_id"], "probability_up": probability}))


if __name__ == "__main__":
    main()
