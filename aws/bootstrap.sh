#!/usr/bin/env bash
set -euxo pipefail
apt-get update
apt-get install -y docker.io docker-compose-v2
systemctl enable --now docker
usermod -aG docker ubuntu
mkdir -p /opt/mlops-activity
chown ubuntu:ubuntu /opt/mlops-activity
