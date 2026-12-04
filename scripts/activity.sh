#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
cd "$(dirname "$0")/.."
compose=(docker compose -f docker-compose.yml)
if [ -s secrets/slack_webhook ]; then
  compose+=(-f compose.slack.yml)
fi
case "${1:-help}" in
  up) "${compose[@]}" up -d ;;
  stop) "${compose[@]}" stop ;;
  status) "${compose[@]}" ps ;;
  airflow-up) docker compose -f compose.airflow.yml up -d ;;
  airflow-stop) docker compose -f compose.airflow.yml stop ;;
  jupyter) exec "$HOME/.venvs/mlops-activity/bin/jupyter" lab --ip=127.0.0.1 --no-browser ;;
  slack-up)
    test -s secrets/slack_webhook || { echo 'Create secrets/slack_webhook first'; exit 1; }
    docker compose -f docker-compose.yml -f compose.slack.yml up -d alertmanager ;;
  *) echo 'Usage: bash scripts/activity.sh {up|stop|status|airflow-up|airflow-stop|jupyter|slack-up}' ;;
esac
