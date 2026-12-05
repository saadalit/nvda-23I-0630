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
if ! sudo test -s .destination-key; then
    sudo sh -c 'umask 077; python3 -c "import secrets; print(secrets.token_hex(32))" > .destination-key'
    sudo chown 65532:65532 .destination-key
    sudo chmod 0400 .destination-key
fi
"${compose[@]}" config --quiet
"${compose[@]}" up -d --no-build --no-deps --force-recreate destination
curl -fsS --retry 8 --retry-all-errors http://127.0.0.1:18083/destination >/dev/null
"${compose[@]}" exec -T destination python -c 'import sqlite3; db=sqlite3.connect("file:/course-evidence/agent.sqlite3?mode=ro", uri=True); db.execute("SELECT 1 FROM attempts LIMIT 1").fetchall()' </dev/null
if ! grep -q '^        # NVDA public inspection$' Caddyfile; then
    umask 077
    cp -p Caddyfile Caddyfile.before-direct-inspection
    python3 - <<'PYTHON'
import re
from pathlib import Path

path = Path("Caddyfile")
contents = path.read_text()
auth = re.search(r"(?m)^    basic_auth \{\n(?:        [^\n]+\n)+    \}\n", contents)
route = "    route {\n"
if contents.count(route) != 1:
    raise SystemExit("Expected one course gateway route")
fragment = Path("aws/relay/caddy-route.txt").read_text()
if auth:
    contents = contents[:auth.start()] + contents[auth.end():]
    private_routes = "".join("    " + line for line in auth.group().splitlines(keepends=True))
    previous = re.compile(r"(?m)^        @destination \{\n.*?^        reverse_proxy @destination [^\n]+\n.*?^        \}\n", re.S)
    contents = previous.sub("", contents, count=1)
    updated = contents.replace(route, route + fragment + private_routes)
else:
    start = contents.index(route) + len(route)
    end = contents.index("        basic_auth {", start)
    if not contents[start:end].startswith("        # NVDA public destination prompt\n"):
        raise SystemExit("Unrecognized course gateway route")
    updated = contents[:start] + fragment + contents[end:]
path.write_text(updated)
PYTHON
    if ! "${compose[@]}" run -T --rm --no-deps --entrypoint caddy gateway validate --config /etc/caddy/Caddyfile </dev/null; then
        cat Caddyfile.before-direct-inspection > Caddyfile
        exit 1
    fi
    "${compose[@]}" restart gateway
fi
"${compose[@]}" ps --services --status running
REMOTE
curl --fail --silent --show-error --retry 4 --retry-all-errors "https://$host/" | grep -q 'id="readiness"'
curl --fail --silent --show-error "https://$host/destination-demo" | grep -q 'id="settings"'
curl --fail --silent --show-error "https://$host/ready"
umask 077
mkdir -p secrets
key=$(ssh "${options[@]}" "$remote" 'sudo cat /opt/nvda-course/.destination-key')
[[ "$key" =~ ^[0-9a-f]{64}$ ]]
printf 'https://%s/destination-demo#settings=%s\n' "$host" "$key" > secrets/ec2-destination-link.txt
printf '\nOwner settings link saved to secrets/ec2-destination-link.txt\n'
