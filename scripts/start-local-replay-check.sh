#!/usr/bin/env bash
set -euo pipefail
export CODE_REVISION
CODE_REVISION=$(git rev-parse HEAD)
export SLACK_WEBHOOK_URL
SLACK_WEBHOOK_URL=$(tr -d '\r\n' < secrets/slack_webhook)
[[ "$SLACK_WEBHOOK_URL" == https://hooks.slack.com/services/* ]]
build=--build
if [[ -n "${NVDA_IMAGE:-}" ]]; then
    build=--no-build
fi
docker compose -f compose.yaml -f compose.mock.yaml -f compose.slack-test.yaml up "$build" -d
python3 scripts/verify-local-replay.py --slack
