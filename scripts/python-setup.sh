#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
export UV_HTTP_TIMEOUT=120 UV_HTTP_RETRIES=8 UV_CONCURRENT_DOWNLOADS=4
cd "$(dirname "$0")/.."
export UV_CACHE_DIR="$HOME/.cache/uv"
test -f requirements.lock || uv pip compile requirements.in -o requirements.lock
test -x "$HOME/.venvs/mlops-activity/bin/python" || uv venv --python /usr/bin/python3.12 "$HOME/.venvs/mlops-activity"
uv pip sync --python "$HOME/.venvs/mlops-activity/bin/python" requirements.lock
test -f requirements-drift.lock || uv pip compile requirements-drift.in -o requirements-drift.lock
test -x "$HOME/.venvs/mlops-drift/bin/python" || uv venv --python /usr/bin/python3.12 "$HOME/.venvs/mlops-drift"
uv pip sync --python "$HOME/.venvs/mlops-drift/bin/python" requirements-drift.lock
"$HOME/.venvs/mlops-activity/bin/python" -m ipykernel install --user --name mlops-activity --display-name 'MLOps Activity (WSL)'
