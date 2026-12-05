# MLOps activity environment

Preparation for December 5, 2026. This repository contains infrastructure and disposable verification checks. Implement the activity's classifier, inference API, exporter, ingestion, and retraining logic when the actual specification arrives.

## Open and start

Use Ubuntu-24.04 in Windows Terminal. Source configuration lives at `/mnt/d/FAST NUCES/7th Semester/MLOps/Project`; Linux runtime files are copied to `/home/saadalit/mlops-activity` by `scripts/sync-runtime.sh`. Edit the source, then sync while services are stopped. Never edit both copies independently.

VS Code Server and Python/Jupyter/Docker/YAML extensions are installed in WSL. Open the source folder using `code .` from its WSL directory. Select interpreter `~/.venvs/mlops-activity/bin/python` and the `MLOps Activity (WSL)` notebook kernel. `scripts/install-wsl-editor.sh` can reinstall the remote extensions after a VS Code Server installation.

From PowerShell in this directory:

```powershell
powershell -ExecutionPolicy Bypass -File .\Start-Activity.ps1
```

From WSL:

```bash
cd '/mnt/d/FAST NUCES/7th Semester/MLOps/Project'
bash scripts/sync-runtime.sh
cd ~/mlops-activity
bash scripts/activity.sh up
source ~/.venvs/mlops-activity/bin/activate
```

Open Grafana http://localhost:3000 (user `admin`), MLflow http://localhost:5000, Prometheus http://localhost:9090, Alertmanager http://localhost:9093. Passwords are in the ignored `.env`; view them locally. Do not paste them into chat. Grafana is provisioned with the Prometheus datasource and activity dashboard.

Run `bash scripts/activity.sh stop` to stop the core stack. From PowerShell, `powershell -ExecutionPolicy Bypass -File .\Stop-Activity.ps1` also stops Airflow, the activity Kubernetes node, and the launcher's WSL keepalive. Persistent named volumes retain data. Do not use `docker system prune` or broad volume deletion because older assignment resources exist.

## Optional tools

```bash
bash scripts/activity.sh airflow-up   # http://localhost:8080, admin; password in .env
bash scripts/activity.sh airflow-stop
bash scripts/activity.sh jupyter     # token URL appears in terminal
source ~/.venvs/mlops-drift/bin/activate
```

Airflow uses a separate PostgreSQL instance and LocalExecutor. Its `standalone` command starts the local development components; this configuration is for the course environment, not a production Airflow installation. Dags belong in `airflow/dags`. Its simple auth manager password file is generated from `.env`.

MLflow uses a persistent SQLite database and artifact volume. Host clients use `http://localhost:5000`; containers attached to the core Compose network use `http://mlflow:5000`. The test experiment is `readiness-smoke`.

## Add the activity exporter

Set `monitoring/targets/model.json` to a file-discovery target:

```json
[{"targets":["host.docker.internal:8000"],"labels":{"environment":"activity"}}]
```

Prometheus reloads that target file automatically. For a Compose application, attach it to the core network and use its service name. For AWS, use the public host and port 80. Keep this file empty until the application exists.

Implement the rubric's eight metrics. `response_delay_seconds` is a gauge for the latest observation; add a separate histogram if percentile latency is required. `feature_distribution_drift_detected` is an optional additional gauge for separate feature-drift alerts. Confirm distribution-change versus feature-drift semantics against tomorrow's specification.

Alert rules use 30 seconds of persistence, accuracy threshold 0.8, and delay threshold 2 seconds. Edit `monitoring/rules.yml` if the activity specifies different thresholds; recreate Prometheus after rule changes. Counters must remain monotonically increasing within a process lifetime; do not label metrics with raw records or unbounded identifiers. Alertmanager only sends notifications; application/orchestration code must trigger retraining and redeployment.

Slack is disabled by default. Follow MANUAL_ACTIONS.md, then run `bash scripts/activity.sh slack-up`. Never commit the webhook.

From PowerShell, `powershell -ExecutionPolicy Bypass -File .\Set-SlackWebhook.ps1` prompts for the URL with hidden input, stores it in the ignored secret file, syncs the runtime, and enables the receiver. Subsequent normal startup preserves Slack whenever the saved webhook exists. The helper does not send a test message.

## Reproduce and verify

`bash scripts/bootstrap.sh` installs prerequisites and tools, resolves/installs Python packages, generates local secrets, builds MLflow, and starts the core stack. For an already prepared environment use the existing locks with `uv pip sync --python ~/.venvs/mlops-activity/bin/python requirements.lock`; do not rerun resolution immediately before the activity.

Run `bash scripts/validate.sh` for config checks, rule tests, service checks, a disposable MLflow experiment, DVC restoration, and an Evidently report. `bash scripts/inventory.sh` records installed versions and images under `reports/`. Read READINESS.md for actual observed results and pending work.

WSL configuration was backed up to `C:\Users\HP\.wslconfig.mlops-backup`; the environment now permits 8 GB memory and 4 GB swap. Docker storage and package caches use Linux storage backed by C:, not the limited D: partition. Stop Airflow before starting Kubernetes if memory pressure develops.

## AWS

Use profile `mlops-activity` and selected Region `ap-southeast-2`. The new AWS experience uses browser login and AWS Settings for project billing/team management. No static access keys are required for human login. Agent Toolkit's service uses `us-east-1` only for toolkit operations; deploy course resources in `ap-southeast-2`.

Agent Toolkit installed its AWS skills and configured Codex. The latest MCP proxy 2.0.0 currently fails dependency resolution (`beartype==0.22.9` conflicts with FastMCP 4.2.0's `beartype>=0.23.0rc2`). A per-connection uv configuration at `~/.codex/aws-proxy-uv.toml` excludes that release by upload date and selects tested proxy 1.8.0 on Python 3.12. The generated command/arguments are preserved. `Configure-AwsProxyCompatibility.ps1` reapplies this fix if the toolkit rewrites its configuration. Review and remove the cutoff only after a newer proxy version passes its startup test. Restart Codex to load the connection.

The user requires zero out-of-pocket spending. No cloud deployment is authorized during this setup. Terraform remains preparation-only with `credits_verified=false`; authentication and toolkit installation do not establish deployment readiness. Any future deployment requires an explicit request and confirmation that the project plan covers compute, EBS, public IPv4, transfer, and any S3 usage without payment.

After verifying credits and permissions, copy `aws/terraform.tfvars.example` to an ignored `aws/terraform.tfvars`, enter the public SSH key path and current public IPv4 `/32`, then review `terraform -chdir=aws plan`. A default VPC is required. The template creates one t3.small, 20 GB encrypted gp3 disk, public HTTP, and restricted SSH. It creates no managed Kubernetes, database, load balancer, NAT gateway, or S3 bucket.

Upload `aws/compose.deploy.yml` to `/opt/mlops-activity/compose.yml` on EC2 and supply `MODEL_IMAGE` after the application exists. It expects port 8000, `/predict`, and `/metrics`. For monitoring administration, use SSH tunnels; never expose Grafana, Prometheus, Alertmanager, or MLflow directly to the internet. Do not expose real sensitive data through the activity's public demonstration API.

When finished, run `terraform -chdir=aws destroy` and verify EC2 instances, volumes, and any manually created S3 data or addresses are removed. Stopping an instance does not delete its disk or other chargeable resources.
