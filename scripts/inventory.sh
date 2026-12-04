#!/usr/bin/env bash
set -u
export PATH="$HOME/.local/bin:$HOME/.venvs/mlops-activity/bin:$PATH"
cd "$(dirname "$0")/.."
mkdir -p reports
{
  date -Iseconds
  uname -a
  free -h
  df -h /
  git --version
  uv --version
  docker version
  docker compose version
  aws --version
  terraform version
  kubectl version --client
  kind version
  helm version --short
  gh --version
  docker ps -a --format '{{.Names}} {{.Status}}'
  docker image ls --digests
} > reports/inventory.txt 2>&1
