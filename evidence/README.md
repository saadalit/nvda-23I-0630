# Assessment evidence

The model manifest holds local model lineage and validation metrics. Raw CSVs, model binaries, raw replay observations, and runtime receipts stay on the owner's machine. The supplied instructor CSV can recreate the two DVC snapshots using the documented normalization. The deployment reproduces model fitting and MLflow tracking from that input.

Use `docker compose cp app:/evidence/. evidence/runtime/` to recover runtime traces and artifacts. The local mock reports demonstrate the protocol before the instructor's session. Live receipts and grading are pending until the instructor releases replay.

- [Local replay](local-replay.json) records real application requests to the isolated simulator, post-restart receipt recovery, and the two approved Slack notifications.
- [Hosted verification](hosted-verification.json) records the HTTPS access checks, the real input hash, and the scheduled EC2 termination.
