# Assessment evidence

The model manifest holds local model lineage and validation metrics. Collaborators can retrieve both normalized development snapshots using `dvc pull` from the private clone. The original multi-stock CSV, credentials, model binaries, raw replay observations, and runtime receipts are excluded from Git. The deployment reproduces model fitting and MLflow tracking from the versioned input.

Use `docker compose cp app:/evidence/. evidence/runtime/` to recover runtime traces and artifacts. The local mock reports demonstrate the protocol before the instructor's session. Live receipts and grading are pending until the instructor releases replay.

- [Local replay](local-replay.json) records real application requests to the isolated simulator, post-restart receipt recovery, and the two approved Slack notifications.
- [Hosted verification](hosted-verification.json) records the HTTPS access checks, the real input hash, and the scheduled EC2 termination.
- [Historical drift](historical-nvda-drift.json) records distribution statistics from real NVDA windows and the candidate evidence that led to rejection.
- [Monitoring audit](monitoring-audit.json) captures live Prometheus and Grafana queries and the Slack request counter.
- [Airflow audit](airflow-audit.json) records a successful three-task DAG run and the serving MLflow run.
- [Kubernetes bonus](kubernetes-bonus.json) records rollout, scaling and endpoint checks on both inspection replicas.

- [Follow-up model study](model-sensitivity.json) records development folds, calibration, candidate gate results and drift episodes. The original holdout remains in the model manifest.
