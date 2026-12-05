#!/usr/bin/env bash
set -euo pipefail
compose=(docker compose -f compose.yaml -f compose.mock.yaml)
before=$(curl -fsS http://127.0.0.1:8000/ready | jq -r .model_version)
before_receipt=$(curl -fsS http://127.0.0.1:8000/agent/status | jq -r .last_receipt_id)
[[ "$before_receipt" != null ]]
"${compose[@]}" restart app
ready=$(curl -fsS --retry 8 --retry-all-errors http://127.0.0.1:8000/ready | jq -r .model_version)
[[ "$before" == "$ready" ]]
[[ "$before_receipt" == "$(curl -fsS http://127.0.0.1:8000/agent/status | jq -r .last_receipt_id)" ]]
mkdir -p reports/nvda-compose-runtime
"${compose[@]}" cp app:/evidence/. reports/nvda-compose-runtime/
jq -ne --arg model "$ready" --arg receipt "$before_receipt" \
  '{status:"PASS",model_version:$model,recovered_receipt:$receipt}'
