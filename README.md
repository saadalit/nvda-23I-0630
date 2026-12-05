# NVDA Market Intelligence

An unattended MLOps service for student **23I-0630**. Given the completed
NVIDIA trading sessions visible through day t, it estimates the probability
that NVDA will close higher on the next exchange session. The service records
its inputs, model version, decision, and delivery receipt so each forecast can
be reproduced and audited.

[Start locally](#start-locally) · [Instructor replay](#instructor-replay) ·
[System design](#system-design) · [Submission](#submission)

## Start locally

Use Linux or WSL with Git, Docker Compose, and DVC 3.67.1 through `uvx`.
The private repository includes both normalized NVDA snapshots and the exact
archived grading model through DVC.

```sh
uvx --from dvc==3.67.1 dvc pull
sha256sum -c data/SHA256SUMS
test -f .env || cp .env.example .env
docker compose up --build -d
curl -fsS http://127.0.0.1:8000/ready
```

An empty evidence volume triggers initial training. Readiness returns HTTP
503 until a verified model can be loaded. Leave `MARKET_API_URL` blank for
offline work. Stop the services with `docker compose down` to retain evidence,
tracking data, and monitoring volumes.

| Task | Command |
|---|---|
| Test inside the built app | `docker compose exec -T app python -m pytest -q` |
| Train inside the built app | `docker compose exec -T app python -m src.model` |
| Inspect containers | `docker compose ps` |
| Copy model and replay evidence | `docker compose cp app:/evidence/. evidence/runtime/` |

In offline mode the training command fits and activates a model from the local
CSV. In replay mode it logs a candidate from the currently validated history.
During grading, the autonomous worker owns training and promotion. The
[contributor guide](CONTRIBUTING.md) shows how to verify the exact archived
artifact against the manifest rather than fit a replacement.

## Instructor replay

Put the instructor-provided address in the private `.env`.

```dotenv
MARKET_API_URL=https://instructor-market.example
```

**This is the only instructor-supplied value required.** Leave `DATA_MODE`,
`MARKET_API_TOKEN`, and `SESSION_ID` blank. The repository defaults to roll
number `23I-0630`. A nonempty URL starts replay, and the first valid
`GET /v1/session` response supplies the session ID. The client sends no bearer
header in this setup. Optional token and session fields support the original
written contract when an instructor explicitly supplies them. An explicit
`DATA_MODE=offline` always keeps network replay disabled.

Use the same `docker compose up --build -d` command after setting the URL.
The instructor endpoint must be reachable from the machine running Compose.
For a course server accessible only from the campus network, run Compose on
that network. The following paths are on the **instructor** server.

| Endpoint | Purpose |
|---|---|
| `GET /v1/session` | Discover the replay session and read the phase, deadline, and next exchange date. |
| `GET /v1/bars` | Fetch and validate the currently visible OHLCV snapshot. |
| `POST /v1/predictions` | Submit one forecast or justified abstention and persist the receipt. |
| `POST /v1/agent-events` | Send validation, drift, training, and promotion evidence. |

The listener waits through `WAITING`, processes new `OPEN` events, and avoids
new submissions in `CLOSED`. At `FINISHED` it settles the final available
label and continues eligible receipt recovery to the evidence cutoff.
[Lifecycle decisions](DECISIONS.md#3-replay-and-receipt-integrity) explain how
the stored session identity and exact payload survive a restart.

### Rehearse locally

```sh
docker compose -f compose.yaml -f compose.mock.yaml up --build -d
python3 scripts/verify-local-replay.py
python3 scripts/verify-monitoring.py --require-replay
```

The mock only accepts requests with no bearer header. It advertises its own
session ID, supplies a valid event and an event with a missing close, then
repairs the bar for final label settlement. Run each rehearsal on fresh
fixture state so existing receipts do not mask duplicate-event behavior.
Use the approved `SLACK_WEBHOOK_URL` and test overlay only for an authorized
Slack delivery check.

## System design

```mermaid
flowchart LR
    A[Instructor session and bars] --> B[Validate OHLCV and event identity]
    B --> C[Forecast or abstain]
    B --> D[Drift and matured performance checks]
    D --> E[Train candidate in a background worker]
    E --> F[Compare candidate and incumbent]
    F -->|Pass| G[Activate verified model]
    G --> C
    C --> H[Persist exact payload and receipt]
    H --> I[Deliver evidence]
```

Valid snapshots update local history. Invalid snapshots are archived and
produce an `INVALID_DATA` abstention. New model deployments pause while data
quality is unresolved. Raw-volume skewness, return and volatility changes,
and matured forecast error can trigger training. The background worker waits
for enough valid labeled data and promotes only candidates that beat the
incumbent on the same held-out rows.

### Student endpoints and observability

| Service | Local access |
|---|---|
| Student API | [OpenAPI docs](http://127.0.0.1:8000/docs) |
| MLflow | [Model runs](http://127.0.0.1:15000) |
| Prometheus | [Scrape targets](http://127.0.0.1:19090/targets) |
| Grafana | [Replay dashboard](http://127.0.0.1:13000/d/nvda-market) |
| Alertmanager | [Alerts](http://127.0.0.1:19093/#/alerts) |

`/health` checks process liveness, `/ready` identifies the serving model, and
`/prediction/latest` returns the last attempted prediction. `/agent/status`
reports lifecycle state and last receipt. `/market/status` shows the validated
current and previous OHLCV records and the server-provided target date.
`/model/lineage` identifies the exact artifact and tracking run. Prometheus
scrapes `/metrics`, and Grafana plots data quality, volume skewness, drift,
submission latency, Brier loss, and retraining outcomes.

Grafana uses `admin` with the private `GRAFANA_PASSWORD`. The root
`compose.yaml` is the grading stack. The older `docker-compose.yml` serves
the earlier preparation activity and should be selected explicitly.

### Optional deployment checks

- **Airflow** verifies both DVC snapshots, service readiness, and the exact
  MLflow run and artifact behind the serving model.

  ```sh
  python3 scripts/configure.py
  docker compose -f compose.airflow.yml -f compose.airflow.nvda.yaml up -d
  docker compose -f compose.airflow.yml -f compose.airflow.nvda.yaml exec -T airflow airflow dags test nvda_release_audit
  ```

- **Kubernetes bonus** deploys the inspection API with liveness and readiness
  probes and scales it from one to two offline replicas.

  ```sh
  docker build -t nvda-market:k8s .
  bash scripts/verify-kubernetes.sh
  ```

- **EC2** provides a temporary [instructor inspection page](https://nvda-32-236-233-113.sslip.io/).
  Advanced endpoints use the course login. The page opens directly to
  readiness. The separate `/destination-demo` is an optional POST test tool.
  Export any runtime evidence before the scheduled host termination.

## Submission

**Verified submission release** · `281d2caac8c8a7ac9eabbf148155f19054c9c0a4`
([commit](https://github.com/saadalit/nvda-23I-0630/commit/281d2caac8c8a7ac9eabbf148155f19054c9c0a4) ·
[release CI](https://github.com/saadalit/nvda-23I-0630/actions/runs/47502729415))

This SHA identifies the tested application image deployed on EC2.

**Previous commit on `main`** · [`12ebe5fafc585c06db351b3e278be1496c2cb7d6`](https://github.com/saadalit/nvda-23I-0630/commit/12ebe5fafc585c06db351b3e278be1496c2cb7d6)
· [Latest commit on `main`](https://github.com/saadalit/nvda-23I-0630/commits/main/)

| Item | Location |
|---|---|
| Grading metadata, commands, and required paths | [submission.json](submission.json) |
| Original plan and recorded progress | [PLAN.md](PLAN.md) and [progress.md](progress.md) |
| Model, validation, and deployment decisions | [DECISIONS.md](DECISIONS.md) |
| Instructor follow-up engineering exercise | [challenge.md](challenge.md) |
| AI interaction log and corrections | [prompts.jsonl](prompts.jsonl) |
| Model manifest, DVC lineage, replay and monitoring evidence | [Evidence index](evidence/README.md) |
| Push tests, image build, and private GHCR publication | [GitHub Actions](.github/workflows/validate.yml) |

Submit the private repository URL and final commit SHA through the instructor's
designated channel and confirm that the evaluator can read the repository.
The final SHA is submitted separately from `submission.json`. The simulator
evidence shows application behavior. Actual grading receipts and live scores
depend on the instructor's replay.

### Limitations

The selected tree scored Brier **0.25996** on the historical holdout, versus
**0.25078** for the causal baseline. The comparison does not establish a
forecasting advantage. Short replay windows can delay retraining until enough
labels mature, and invalid snapshots can require abstention. The system is a
simulated research service and does not provide a guarantee of returns.
