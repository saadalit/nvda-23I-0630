#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
export UV_HTTP_TIMEOUT=120 UV_HTTP_RETRIES=8 UV_CONCURRENT_DOWNLOADS=4
cd "$(dirname "$0")/.."
if [[ "$PWD" == /mnt/* ]]; then
  bash scripts/sync-runtime.sh
  exec bash "$HOME/mlops-activity/scripts/build-mlflow.sh"
fi
version=$("$HOME/.venvs/mlops-activity/bin/python" -c 'import importlib.metadata; print(importlib.metadata.version("mlflow"))')
printf 'mlflow==%s\n' "$version" > requirements-mlflow.in
test -f requirements-mlflow.lock || uv pip compile requirements-mlflow.in -o requirements-mlflow.lock
uv pip install --offline --python /usr/bin/python3.12 --target .cache/mlflow-site -r requirements-mlflow.lock
docker compose build mlflow
