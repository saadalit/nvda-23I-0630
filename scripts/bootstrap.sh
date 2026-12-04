#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
sudo apt-get update
sudo apt-get install -y curl jq unzip wget make openssh-client ca-certificates build-essential rsync python3-venv
bash scripts/install-tools.sh
bash scripts/python-setup.sh
python3 scripts/configure.py
python3 scripts/generate-dashboard.py
docker compose pull prometheus grafana alertmanager
bash scripts/build-mlflow.sh
docker compose up -d
