#!/usr/bin/env bash
# Serve a public HTTP health probe using the existing HTTPS gateway's port 80.
set -euo pipefail
state="${NVDA_COURSE_STATE:-$HOME/.local/share/nvda-ec2}"
host=$(cat "$state/host")
[[ "$host" =~ ^nvda-([0-9]{1,3}-){3}[0-9]{1,3}\.sslip\.io$ ]]
ip=${host#nvda-}
ip=${ip%.sslip.io}
ip=${ip//-/.}
options=(-i "$state/id_ed25519" -o "UserKnownHostsFile=$state/known_hosts" -o BatchMode=yes -o ConnectTimeout=10)
ssh "${options[@]}" "ubuntu@$ip" bash -s -- "$host" "$ip" <<'REMOTE'
set -euo pipefail
cd /opt/nvda-course
compose=(sudo docker compose -f compose.yaml -f aws/compose.course.yaml)
if ! grep -q '^# NVDA public HTTP probe v2$' Caddyfile; then
    umask 077
    backup=Caddyfile.before-http-health
    if grep -q '^# NVDA public HTTP probe$' Caddyfile; then
        backup=Caddyfile.before-http-head
    fi
    cp -p Caddyfile "$backup"
    trap 'cat "$backup" > Caddyfile; "${compose[@]}" restart gateway' ERR
    if [[ "$backup" == Caddyfile.before-http-head ]]; then
        sed '/^# NVDA public HTTP probe$/,$d' "$backup" > Caddyfile
    fi
    cat >> Caddyfile <<CADDY

# NVDA public HTTP probe v2
http://$1, http://$2 {
    @health {
        method GET HEAD
        path /health
    }
    handle @health {
        reverse_proxy 127.0.0.1:8000 {
            method GET
            header_up -Authorization
            @healthy status 200
            handle_response @healthy {
                header Content-Type application/json
                header Cache-Control no-store
                respond "{\"status\":\"ok\"}" 200
            }
        }
    }
    handle {
        redir https://$1{uri} 308
    }
}
CADDY
    "${compose[@]}" run -T --rm --no-deps --entrypoint caddy gateway validate --config /etc/caddy/Caddyfile
    "${compose[@]}" restart gateway
    curl -fsS --retry 5 --retry-all-errors -H "Host: $2" http://127.0.0.1/health |
      python3 -c 'import json, sys; assert json.load(sys.stdin) == {"status": "ok"}'
    curl -fsSI -H "Host: $2" http://127.0.0.1/health >/dev/null
    trap - ERR
fi
REMOTE
curl -fsS --max-time 10 "http://$ip:80/health"
printf '\n'
curl --netrc-file "$state/https.netrc" -fsS --max-time 10 "https://$host/ready"
printf '\n'
