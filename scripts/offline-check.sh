#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
cd "$(dirname "$0")/.."
test -x "$HOME/.venvs/mlops-offline-check/bin/python" || uv venv --python /usr/bin/python3.12 "$HOME/.venvs/mlops-offline-check"
test -x "$HOME/.venvs/mlops-drift-offline-check/bin/python" || uv venv --python /usr/bin/python3.12 "$HOME/.venvs/mlops-drift-offline-check"
uv pip sync --offline --python "$HOME/.venvs/mlops-offline-check/bin/python" requirements.lock
uv pip sync --offline --python "$HOME/.venvs/mlops-drift-offline-check/bin/python" requirements-drift.lock
echo 'PASS: locked Python environments reconstructed offline from cache'
