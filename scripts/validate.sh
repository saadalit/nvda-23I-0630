#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:$HOME/.venvs/mlops-activity/bin:$PATH"
cd "$(dirname "$0")/.."
mkdir -p reports
docker compose config --quiet
docker compose -f compose.airflow.yml config --quiet
docker run --rm --entrypoint promtool -v "$PWD/monitoring:/etc/prometheus:ro" prom/prometheus:v3.5.0 check rules /etc/prometheus/rules.yml
docker run --rm --entrypoint promtool -v "$PWD/monitoring:/etc/prometheus:ro" prom/prometheus:v3.5.0 test rules /etc/prometheus/rules.test.yml
docker run --rm --entrypoint amtool -v "$PWD/monitoring:/etc/alertmanager:ro" prom/alertmanager:v0.28.1 check-config /etc/alertmanager/alertmanager.yml
curl -fsS http://localhost:9090/-/ready
curl -fsS http://localhost:9093/-/ready
curl -fsS http://localhost:3000/api/health
python scripts/smoke-python.py
"$HOME/.venvs/mlops-drift/bin/python" scripts/smoke-drift.py
