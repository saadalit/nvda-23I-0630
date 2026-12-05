#!/usr/bin/env bash
set -euo pipefail

# Record an absolute deadline in UTC. EC2 is configured to terminate on OS poweroff.
expiry=$(date -u -d '+7 days' '+%Y-%m-%d %H:%M:%S UTC')
cat > /etc/systemd/system/nvda-course-expiry.service <<'UNIT'
[Unit]
Description=Terminate the temporary NVDA course host
[Service]
Type=oneshot
ExecStart=/usr/bin/systemctl poweroff
UNIT
cat > /etc/systemd/system/nvda-course-expiry.timer <<UNIT
[Unit]
Description=NVDA course access ends after one week
[Timer]
OnCalendar=$expiry
Persistent=true
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now nvda-course-expiry.timer

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends docker.io docker-compose-v2 ca-certificates curl
systemctl enable --now docker
usermod -aG docker ubuntu
install -d -o ubuntu -g ubuntu -m 0750 /opt/nvda-course
touch /opt/nvda-course/.bootstrap-complete
