#!/usr/bin/env bash
set -euo pipefail
umask 077
export PATH="$HOME/.local/bin:$PATH"
state="$HOME/.local/share/nvda-ec2"
instance=$(cat "$state/instance-id")
ip=$(aws ec2 describe-instances --instance-ids "$instance" --profile mlops-activity --region ap-southeast-2 \
  --query 'Reservations[0].Instances[0].PublicIpAddress' --output text)
[[ "$ip" =~ ^([0-9]{1,3}[.]){3}[0-9]{1,3}$ ]]
host="nvda-${ip//./-}.sslip.io"
remote="ubuntu@$ip"
options=(-i "$state/id_ed25519" -o BatchMode=yes -o ConnectTimeout=10 -o ConnectionAttempts=3
         -o StrictHostKeyChecking=accept-new -o "UserKnownHostsFile=$state/known_hosts")
for attempt in $(seq 1 36); do
    if ssh "${options[@]}" "$remote" 'test -f /opt/nvda-course/.bootstrap-complete' 2>/dev/null; then
        break
    fi
    if (( attempt == 36 )); then
        echo "EC2 bootstrap did not report ready" >&2
        exit 1
    fi
    sleep 5
done

password_file="$state/instructor-password"
[[ -f "$password_file" ]] || openssl rand -hex 20 > "$password_file"
hash=$(python3 -W ignore::DeprecationWarning -c 'import crypt,sys; print(crypt.crypt(sys.stdin.read().strip(), crypt.mksalt(crypt.METHOD_BLOWFISH)))' < "$password_file")
[[ "$hash" == '$2'* ]]
cat > "$state/Caddyfile" <<CADDY
{
    admin off
}
$host {
    basic_auth {
        instructor $hash
    }
    route {
        @endpoint {
            method GET HEAD
            path /health /ready /prediction/latest /agent/status /metrics /docs /openapi.json
        }
        reverse_proxy @endpoint 127.0.0.1:8000 {
            header_up -Authorization
        }
        redir / /docs 302
        respond 404
    }
}
CADDY

# Transfer only committed application sources and the explicitly authorized NVDA subset.
commit=$(git rev-parse HEAD)
git archive "$commit" | ssh "${options[@]}" "$remote" 'tar xm -f - -C /opt/nvda-course'
scp -q "${options[@]}" data/nvda.csv data/nvda.csv.dvc "$remote:/opt/nvda-course/data/"
scp -q "${options[@]}" "$state/Caddyfile" "$remote:/opt/nvda-course/Caddyfile"
ssh "${options[@]}" "$remote" "cd /opt/nvda-course && umask 077 && printf '%s\n' DATA_MODE=offline ROLL_NO=23I-0630 CODE_REVISION=$commit > .env && chmod 0644 Caddyfile && chmod 0644 data/nvda.csv data/nvda.csv.dvc"
printf 'machine %s login instructor password %s\n' "$host" "$(cat "$password_file")" > "$state/https.netrc"
printf 'URL: https://%s/docs\nUsername: instructor\nPassword: %s\n' "$host" "$(cat "$password_file")" > secrets/ec2-instructor-access.txt
printf '%s\n' "$host" > "$state/host"

ssh "${options[@]}" "$remote" 'cd /opt/nvda-course && docker compose -f compose.yaml -f aws/compose.course.yaml up -d gateway'
ssh "${options[@]}" "$remote" 'cd /opt/nvda-course && docker compose -f compose.yaml -f aws/compose.course.yaml up --build -d'
