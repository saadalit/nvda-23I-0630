#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
export KUBECONFIG="$HOME/.kube/mlops-activity"
cd "$(dirname "$0")/.."
kubectl get nodes
mkdir -p "$HOME/.cache/mlops-images"
# Docker's containerd store retains a multi-platform index. Export the installed
# platform explicitly so kind does not request missing architectures.
docker save --platform linux/amd64 -o "$HOME/.cache/mlops-images/python-amd64.tar" python:3.12.12-slim
kind load image-archive "$HOME/.cache/mlops-images/python-amd64.tar" --name mlops-activity
kubectl apply -f kubernetes/smoke.yml
kubectl -n mlops-smoke rollout status deployment/smoke --timeout=180s
kubectl -n mlops-smoke logs deployment/smoke
helm lint helm/smoke
helm upgrade --install activity-helm helm/smoke -n mlops-smoke --wait --timeout=180s
kubectl -n mlops-smoke port-forward service/smoke 18080:80 > /tmp/mlops-port-forward.log 2>&1 &
forward_pid=$!
trap 'kill "$forward_pid" 2>/dev/null || true' EXIT
curl --connect-timeout 2 --max-time 5 --retry 20 --retry-connrefused --retry-delay 1 -fsS http://localhost:18080/ >/dev/null
kubectl -n mlops-smoke rollout restart deployment/smoke
kubectl -n mlops-smoke rollout status deployment/smoke --timeout=180s
echo 'PASS: Kubernetes resources, readiness, logs, port-forward, rollout and Helm install'
