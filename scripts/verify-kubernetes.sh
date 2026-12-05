#!/usr/bin/env bash
set -euo pipefail
umask 077
export PATH="$HOME/.local/bin:$PATH"
cluster=${NVDA_KIND_CLUSTER:-nvda-bonus}
namespace=nvda-bonus
if ! kind get clusters | grep -Fxq "$cluster"; then
    kind create cluster --name "$cluster" --wait 120s
fi
config=$(mktemp)
trap 'rm -f -- "$config"' EXIT
kind get kubeconfig --name "$cluster" > "$config"
kubectl --kubeconfig "$config" create namespace "$namespace" --dry-run=client -o yaml | kubectl --kubeconfig "$config" apply -f -
k=(kubectl --kubeconfig "$config" -n "$namespace")
"${k[@]}" create configmap nvda-development-data --from-file=data/nvda.csv --dry-run=client -o yaml | "${k[@]}" apply -f -
kind load docker-image nvda-market:k8s --name "$cluster"
existing=$("${k[@]}" get deployment nvda-inspection --ignore-not-found -o name)
"${k[@]}" apply -f kubernetes/nvda-inspection.yaml
if [[ -n "$existing" ]]; then
    "${k[@]}" rollout restart deployment/nvda-inspection
fi
"${k[@]}" rollout status deployment/nvda-inspection --timeout=150s
"${k[@]}" scale deployment/nvda-inspection --replicas=2
"${k[@]}" rollout status deployment/nvda-inspection --timeout=180s
mapfile -t pods < <("${k[@]}" get pods -l app=nvda-inspection --field-selector=status.phase=Running -o name)
[[ ${#pods[@]} == 2 ]]
for pod in "${pods[@]}"; do
    "${k[@]}" exec "$pod" -- python -c '
import json, urllib.request
base = "http://127.0.0.1:8000"
for path in ("/health", "/ready", "/agent/status"):
    with urllib.request.urlopen(base + path, timeout=5) as response:
        value = json.load(response)
        print(path, value)
        if path == "/ready":
            assert value["ready"] and value["model_version"]
        if path == "/agent/status":
            assert value["state"] == "OFFLINE"
'
done
"${k[@]}" get deployment nvda-inspection
"${k[@]}" get endpointslices -l kubernetes.io/service-name=nvda-inspection
