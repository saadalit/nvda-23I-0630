#!/usr/bin/env bash
# Install the hosted destination page on the existing course instance.
set -euo pipefail
state="${NVDA_COURSE_STATE:-$HOME/.local/share/nvda-ec2}"
host=$(cat "$state/host")
ip=${host#nvda-}
ip=${ip%.sslip.io}
ip=${ip//-/.}
remote="ubuntu@$ip"
options=(-i "$state/id_ed25519" -o "UserKnownHostsFile=$state/known_hosts" -o BatchMode=yes -o ConnectTimeout=10)
tar -cf - aws/compose.destination.yaml aws/relay | ssh "${options[@]}" "$remote"     'cd /opt/nvda-course && tar -xf -'
ssh "${options[@]}" "$remote" 'cd /opt/nvda-course && bash -s' <<'REMOTE'
set -euo pipefail
compose=(sudo docker compose -f compose.yaml -f aws/compose.course.yaml -f aws/compose.destination.yaml)
"${compose[@]}" config --quiet
"${compose[@]}" up -d --no-build --no-deps destination
curl -fsS --retry 8 --retry-all-errors http://127.0.0.1:18083/destination >/dev/null
"${compose[@]}" exec -T destination python -c 'import sqlite3; db=sqlite3.connect("file:/course-evidence/agent.sqlite3?mode=ro", uri=True); db.execute("SELECT 1 FROM attempts LIMIT 1").fetchall()'
if ! grep -q 'reverse_proxy @destination ' Caddyfile; then
    umask 077
    cp -p Caddyfile Caddyfile.before-destination
    python3 - <<'PYTHON'
from pathlib import Path
path = Path("Caddyfile")
contents = path.read_text()
insert = "        @endpoint {"
if contents.count(insert) != 1:
    raise SystemExit("Expected exactly one course endpoint route")
fragment = Path("aws/relay/caddy-route.txt").read_text()
path.write_text(contents.replace(insert, fragment + insert))
PYTHON
    if ! "${compose[@]}" run --rm --no-deps --entrypoint caddy gateway validate --config /etc/caddy/Caddyfile; then
        cat Caddyfile.before-destination > Caddyfile
        exit 1
    fi
    "${compose[@]}" restart gateway
fi
"${compose[@]}" ps --services --status running
REMOTE
curl --netrc-file "$state/https.netrc" --fail --silent --show-error --retry 4 --retry-all-errors "https://$host/" | grep -q 'id="settings"'
curl --netrc-file "$state/https.netrc" --fail --silent --show-error "https://$host/ready"
printf '
'
