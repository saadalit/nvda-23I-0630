# Verified versions

Prepared December 4, 2026, for the December 5 activity.

| Component | Version |
|---|---|
| Ubuntu / Python | 24.04 / 3.12.3 |
| Docker Engine / Compose | 29.1.3 / 2.40.3 |
| uv, WSL / Windows | 0.13.7 / 0.13.12 |
| MLflow client and server | 3.18.0 |
| Evidently | 0.7.23, isolated with pandas 2.3.3 |
| Prometheus / Alertmanager | 3.5.0 / 0.28.1 |
| Grafana | 12.3.0 |
| Airflow / PostgreSQL | 3.1.5-python3.12 / 16.11 |
| kind / cluster | 0.33.0 / Kubernetes 1.37.0 |
| kubectl / Helm | 1.37.3 / 4.3.2 |
| AWS CLI, Windows and WSL | 2.43.2 |
| Terraform / AWS provider | 1.17.3 / 6.75.0 |
| GitHub CLI | 2.106.1 |
| VS Code Server, WSL | 1.149.0; Python/Jupyter/Docker/YAML extensions installed remotely |
| AWS MCP proxy | 1.8.0 on managed Windows Python 3.12.16; compatibility cutoff excludes broken 2.0.0 |

All Python distributions are pinned in `requirements.lock`, `requirements-drift.lock`, and `requirements-mlflow.lock`. Terraform's provider checksums are in `aws/.terraform.lock.hcl`. Actual local Docker image digests and binary versions are recorded in ignored `reports/inventory.txt`.

Airflow 3.1.5 reuses cached image layers and was verified with the configured PostgreSQL/LocalExecutor stack. It is a local course environment; upgrades should be tested separately after the activity. The MLflow image is built offline from the local Python cache inside the Linux runtime directory.
