#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
state=$(docker info --format '{{.Swarm.LocalNodeState}}')
if [ "$state" = inactive ]; then
  address=$(docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}')
  docker swarm init --advertise-addr "$address" > /tmp/mlops-swarm-init.log
fi
trap 'docker stack rm mlops-smoke >/dev/null 2>&1 || true' EXIT
docker stack deploy --resolve-image never -c swarm/stack.yml mlops-smoke
for i in $(seq 1 40); do
  ready=$(docker service ls --filter name=mlops-smoke_smoke --format '{{.Replicas}}')
  [ "$ready" = '2/2' ] && break
  sleep 2
done
test "$ready" = '2/2'
gateway=$(docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}')
curl --connect-timeout 3 --max-time 10 --retry 3 --retry-connrefused --retry-delay 1 -fsS "http://$gateway:18081/" >/dev/null
docker service scale mlops-smoke_smoke=3
docker service update --force --detach=false mlops-smoke_smoke
echo 'PASS: Swarm stack, HTTP, scale and rolling update'
