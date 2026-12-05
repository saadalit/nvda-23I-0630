# Activity command reference

This page covers the earlier preparation tools. Use the [NVDA contributor guide](CONTRIBUTING.md) for the assignment stack, dataset retrieval and current verification commands.

Run in WSL from `~/mlops-activity`. Activate Python with `source ~/.venvs/mlops-activity/bin/activate`. Tools live in `~/.local/bin`; add it to PATH if necessary.

| Purpose | Command |
|---|---|
| Core services | `bash scripts/activity.sh up` |
| Service status/logs | `docker compose ps`; `docker compose logs --tail 50 SERVICE` |
| Stop core | `bash scripts/activity.sh stop` |
| Airflow | `bash scripts/activity.sh airflow-up` |
| Jupyter | `bash scripts/activity.sh jupyter` |
| Smoke checks | `bash scripts/validate.sh` |
| Git changes | `git status`; `git diff`; `git add FILE`; `git commit -m 'message'` |
| Git branch | `git switch -c activity` |
| Docker build | `docker build -t mlops-inference:activity .` (when Dockerfile exists) |
| DVC setup | `dvc init`; `dvc remote add -d local /home/saadalit/mlops-dvc-remote` |
| DVC use | `dvc add data/`; `dvc push`; `dvc pull`; `dvc repro` (when pipeline exists) |
| Optional S3 remote | `dvc remote add s3 s3://YOUR-BUCKET/dvc`; `dvc remote modify --local s3 profile mlops-activity` |
| MLflow client | `export MLFLOW_TRACKING_URI=http://localhost:5000` |
| Kubernetes context | `export KUBECONFIG=$HOME/.kube/mlops-activity` |
| Cluster create | `kind create cluster --name mlops-activity --config kubernetes/kind.yml --kubeconfig "$HOME/.kube/mlops-activity"` |
| Load cached image | `docker save --platform linux/amd64 -o /tmp/python-amd64.tar python:3.12.12-slim`; `kind load image-archive /tmp/python-amd64.tar --name mlops-activity` |
| K8s test | `kubectl apply -f kubernetes/smoke.yml`; `kubectl -n mlops-smoke rollout status deployment/smoke` |
| K8s reachability | `kubectl -n mlops-smoke port-forward service/smoke 18080:80` |
| K8s logs | `kubectl -n mlops-smoke logs deployment/smoke` |
| Helm | `helm lint helm/smoke`; `helm template activity-smoke helm/smoke` |
| Helm install | `helm upgrade --install activity-helm helm/smoke -n mlops-smoke` |
| Cluster stop/start | `docker stop mlops-activity-control-plane`; `docker start mlops-activity-control-plane` |
| Swarm status | `docker info --format '{{.Swarm.LocalNodeState}}'` |
| Swarm init | `docker swarm init --advertise-addr YOUR_WSL_IP` (only if inactive) |
| Swarm test | `docker stack deploy -c swarm/stack.yml mlops-smoke`; `docker service ls` |
| Swarm scale | `docker service scale mlops-smoke_smoke=3` |
| Swarm update | `docker service update --force mlops-smoke_smoke` |
| Remove smoke stack | `docker stack rm mlops-smoke` |
| AWS identity | `aws sts get-caller-identity --profile mlops-activity` |
| AWS plan type | `aws freetier get-account-plan-state --profile mlops-activity --region ap-southeast-2` |
| Terraform validate | `terraform -chdir=aws init -backend=false`; `terraform -chdir=aws validate` |
| AWS resource cleanup | `terraform -chdir=aws destroy` after reviewing resources |

Kubernetes smoke workloads and Swarm stacks are disposable. Do not delete older assignment namespaces, containers, images, or volumes. A local swarm verifies commands but cannot demonstrate resilience across physical machines.

The `.github/workflows` files provide validation plus manual publication/deployment scaffolding. Application code, data/model files, and a root Dockerfile must be added during the activity. Public cloud inference and private administration have different access requirements; keep administration behind SSH tunnels.
