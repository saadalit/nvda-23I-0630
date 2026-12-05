# Implementation progress

| Task | Status | Verification and evidence | Next step |
|---|---|---|---|
| Planning | In progress | Reviewed both instruction files. Source CSV has 1,259 NVDA rows, 2013-02-08 to 2018-02-07. Existing private repo uses manual preparation workflows. WSL has Docker Compose 2.40.3, Python 3.12.3 and DVC 3.67.1. | Verify dependencies and normalize data. |
| Release inputs | Partially resolved | User confirmed `23I-0630`, local-only data, private repository rename, and labeled test alerts in `#mlops-alerts`. GitHub confirmed the repo remains private after rename. | Instructor challenge, access identity, and real replay credentials remain pending. |
| Data | Verified locally | `python -m pytest -q tests/test_data.py` passed 10 checks. DVC tracks 1,000 and 1,259 row snapshots derived from the original CSV. | Verify clean recovery from local input and train both revisions. |
| Model | Verified locally | 12 tests passed. Two actual MLflow runs completed (`0239e57b03ca475aba113ae1c62b39bf`, `4e8ec7bd441149418a19a2ba52a74e5f`). Full snapshot Brier 0.2600 versus baseline 0.2508. Serialized artifact probabilities matched on reload. | Implement replay, evidence and adaptation. |
| Replay | Verified in mock | 15 tests passed, including a lost acknowledgement, byte-identical retry after restart in CLOSED, event identity race, invalid-data abstention, and evidence upload after FINISHED. | Exercise adapted serving against a local HTTP replay stack. |
| Adaptation | Verified locally | 16 tests passed. Real MLflow candidates were blocked, resumed, promoted or rejected on synthetic shifted and stable histories. Invalid promoted bytes fell back to the original artifact. | Build and exercise the Compose deployment. |
| Operations | Compose validation passed | Root Compose and mock/Slack overlays validate together. The stack uses distinct monitoring ports and volumes. App lock was resolved for Python 3.12 and the first image build is running. | Verify live endpoints, clean startup, and labeled Slack delivery. |
| CI/CD | Workflow implemented | User selected the local self-hosted runner. Pushes and same-repository pull requests run Compose and rule checks, dependency checks, and tests in the built image. Main and release builds publish that image to private GHCR. | Confirm push-triggered CI and record the registry digest. |
