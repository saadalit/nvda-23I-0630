#!/usr/bin/env bash
set -euo pipefail
bash scripts/check-release-tree.sh
docker compose -f compose.yaml config --quiet
docker compose -f compose.yaml -f compose.mock.yaml -f compose.slack-test.yaml config --quiet
docker run --rm --user "$(id -u):$(id -g)" --entrypoint promtool -v "$PWD/monitoring/nvda:/config:ro" \
  prom/prometheus:v3.5.0 check rules /config/rules.yml /config/rules.slack-test.yml
docker run --rm --user "$(id -u):$(id -g)" --entrypoint amtool -v "$PWD/monitoring/nvda:/config:ro" \
  prom/alertmanager:v0.28.1 check-config /config/alertmanager.yml /config/alertmanager.slack.yml
