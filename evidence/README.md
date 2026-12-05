# Assessment evidence

The model manifest holds grading artifact lineage and validation metrics.
Collaborators can use `dvc pull` from the private clone to retrieve both
normalized development snapshots and the exact grading artifact. The
[original MLflow run export](mlflow-runs.json) preserves both training runs.
The multi-stock CSV, credentials, raw replay observations, and runtime receipts
stay outside the repository.

Use `docker compose cp app:/evidence/. evidence/runtime/` to recover runtime traces and artifacts. The local mock reports demonstrate the protocol before the instructor's session. Live receipts and grading are pending until the instructor releases replay.

- [Local replay](local-replay.json) records real application requests to the isolated simulator, post-restart receipt recovery, and the two approved Slack notifications.
- [URL-only replay](url-only-compose.json) records session discovery, accepted predictions and abstentions, and receipt persistence without a token or session setting.
- [Hosted verification](hosted-verification.json) records the HTTPS access checks, the real input hash, and the scheduled EC2 termination.
- [Historical drift](historical-nvda-drift.json) records distribution statistics from real NVDA windows and the candidate evidence that led to rejection.
- [Monitoring audit](monitoring-audit.json) captures live Prometheus and Grafana queries and the Slack request counter.
- [Airflow audit](airflow-audit.json) records a successful three-task DAG run and the serving MLflow run.
- [Kubernetes bonus](kubernetes-bonus.json) records rollout, scaling and endpoint checks on both inspection replicas.
- [Follow-up model study](model-sensitivity.json) records development folds, calibration, candidate gate results and drift episodes. The original holdout remains in the model manifest.
- [Volume-skew check](volume-skew-check.json) records the original DVC window and a controlled spike experiment.
