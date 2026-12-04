#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# uv already caches installed distributions. This creates a portable wheel cache too.
python3 -m venv "$HOME/.venvs/mlops-download"
"$HOME/.venvs/mlops-download/bin/python" -m pip download --timeout 120 --retries 8 -r requirements.lock -d "$HOME/.cache/mlops-wheels"
"$HOME/.venvs/mlops-download/bin/python" -m pip download --timeout 120 --retries 8 -r requirements-drift.lock -d "$HOME/.cache/mlops-wheels"
