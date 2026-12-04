#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
for attempt in 1 2 3 4 5; do
  if docker compose -f compose.airflow.yml pull; then exit 0; fi
  echo "Image pull failed (attempt $attempt); retrying cached download" >&2
  sleep 3
done
exit 1
