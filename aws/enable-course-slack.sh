#!/usr/bin/env bash
set -euo pipefail
state="$HOME/.local/share/nvda-ec2"
host=$(cat "$state/host")
ip=${host#nvda-}
ip=${ip%.sslip.io}
ip=${ip//-/.}
webhook=$(tr -d '\r\n' < secrets/slack_webhook)
[[ "$webhook" == https://hooks.slack.com/services/* ]]
printf '%s\n' "$webhook" | ssh -i "$state/id_ed25519" -o "UserKnownHostsFile=$state/known_hosts" \
  -o BatchMode=yes -o ConnectTimeout=10 "ubuntu@$ip" '
    set -eu
    cd /opt/nvda-course
    umask 077
    IFS= read -r webhook
    grep -v "^SLACK_WEBHOOK_URL=" .env > .env.next
    printf "SLACK_WEBHOOK_URL=%s\n" "$webhook" >> .env.next
    mv .env.next .env
    docker compose -f compose.yaml -f aws/compose.course.yaml up -d --no-deps alertmanager
    curl -fsS --retry 5 --retry-all-errors http://127.0.0.1:19093/api/v2/status | grep -q "receiver: slack"
  '
