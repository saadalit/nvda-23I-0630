#!/usr/bin/env bash
set -euo pipefail
state="$HOME/.local/share/nvda-ec2"
host=$(cat "$state/host")
url="https://$host"
request=(curl --noproxy '*' --connect-timeout 6 --max-time 12)
for attempt in $(seq 1 60); do
    if "${request[@]}" -fsS --netrc-file "$state/https.netrc" "$url/ready" > "$state/public-ready.json" 2>/dev/null; then
        break
    fi
    if (( attempt == 60 )); then
        echo "Authenticated HTTPS readiness has not passed" >&2
        exit 1
    fi
    sleep 5
done
code=$("${request[@]}" -sS -o /dev/null -w '%{http_code}' "$url/health")
[[ "$code" == 401 ]]
"${request[@]}" -fsS --netrc-file "$state/https.netrc" "$url/health"
printf '\n'
jq -e '.ready and (.model_version | type == "string")' "$state/public-ready.json"
"${request[@]}" -fsS --netrc-file "$state/https.netrc" "$url/agent/status"
printf '\n'
"${request[@]}" -fsS --netrc-file "$state/https.netrc" "$url/docs" >/dev/null
printf 'HTTPS inspection available at %s/docs\n' "$url"

ip=${host#nvda-}
ip=${ip%.sslip.io}
ip=${ip//-/.}
ssh -i "$state/id_ed25519" -o "UserKnownHostsFile=$state/known_hosts" -o BatchMode=yes \
    -o ConnectTimeout=10 -o ConnectionAttempts=3 "ubuntu@$ip" bash -s -- "${1:-inspect}" <<'REMOTE'
set -euo pipefail
cd /opt/nvda-course
printf 'Hosted NVDA CSV SHA-256: '
sha256sum data/nvda.csv | cut -d ' ' -f 1
if [[ "$1" == "--start-week" ]] && [[ ! -f .week-confirmed ]]; then
    expiry=$(date -u -d '+7 days' '+%Y-%m-%d %H:%M:%S UTC')
    sudo sed -i "s/^OnCalendar=.*/OnCalendar=$expiry/" /etc/systemd/system/nvda-course-expiry.timer
    sudo systemctl daemon-reload
    sudo systemctl restart nvda-course-expiry.timer
    touch .week-confirmed
fi
systemctl is-active nvda-course-expiry.timer
systemctl cat nvda-course-expiry.timer | sed -n 's/^OnCalendar=/Scheduled termination: /p'
REMOTE
