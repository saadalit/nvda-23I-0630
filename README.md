# NVDA Market Intelligence

An unattended research service that estimates the probability NVDA will close higher in the next exchange session. It uses completed OHLCV bars, keeps a verifiable record of each decision, and adapts to observed changes in input or matured performance.

## Start locally

Clone the private repository after accepting the GitHub invitation. Use Linux or WSL with Git, Docker Engine and Compose, and DVC 3.67.1 or `uvx`. Repository access includes the two normalized NVDA snapshots. See [the DVC instructions](data/SNAPSHOTS.md) for content hashes and how to update them.

[Contributor setup](CONTRIBUTING.md) covers task branches, local checks and CI ownership. The [assessment audit](docs/assessment-audit.md) maps each tool to observed evidence.

```sh
uvx --from dvc==3.67.1 dvc pull
sha256sum -c data/SHA256SUMS
test -f .env || cp .env.example .env
docker compose up --build -d
docker compose ps
docker compose exec -T app python -m pytest -q
docker compose exec -T app python -m src.model
```

The final two commands are the test and train entry points. An empty evidence volume trains and verifies the initial model automatically. Explicit offline training fits and installs an artifact. Explicit replay training reads currently visible validated history and logs a candidate. Scheduled replay promotion uses the autonomous gate. For a second MLflow snapshot run, mount/reconstruct `nvda-initial.csv` alongside the full snapshot and pass `--dataset /data/nvda-initial.csv` in a separate offline environment to avoid changing the release model.

| Service | Local URL |
|---|---|
| Student API | [8000](http://127.0.0.1:8000/docs) |
| MLflow | [15000](http://127.0.0.1:15000) |
| Grafana | [13000](http://127.0.0.1:13000/d/nvda-market) |
| Prometheus | [19090](http://127.0.0.1:19090/targets) |
| Alertmanager | [19093](http://127.0.0.1:19093/#/alerts) |

Grafana uses user `admin` and the private value of `GRAFANA_PASSWORD` when provided. The loopback ports differ from the [earlier preparation stack](PREPARATION.md). The `docker-compose.yml` file is retained for that stack and is used only via `-f docker-compose.yml`.

The dashboard uses stat cards for session totals, a state timeline and latest-state card for drift, time series for latency and matured Brier loss, and a bar gauge for retraining outcomes. The drift panels distinguish clear, flagged and unassessed checks. The latency panel uses a 30-minute rolling window and hides P95 when there are fewer than approximately five observations. Run `python3 scripts/verify-monitoring.py --require-replay` after the local mock to exercise the provisioned Grafana panel queries against the running services.

## Replay and operational checks

Set the keys in `.env.example` in your private `.env`. `ROLL_NO` is a string. For replay use `DATA_MODE=replay`, the instructor's HTTPS `MARKET_API_URL` base URL, `MARKET_API_TOKEN`, and `SESSION_ID`. Set `EVIDENCE_DEADLINE_UTC` if the instructor announces the cutoff separately from the session response. Server polling takes precedence over `POLL_SECONDS`. The same Compose startup command launches the authenticated listener automatically. Configure the approved `SLACK_WEBHOOK_URL` to enable Slack.

For development, use the local mock overlay. Leave Slack blank for routine tests. The separate Slack test overlay relabels the application metric alert as a test. Use it only for an authorized delivery check. Offline and mock testing require no AWS credentials or instructor-issued API token.

```sh
docker compose -f compose.yaml -f compose.mock.yaml up --build -d
curl -fsS http://127.0.0.1:8000/ready
curl -fsS -X POST http://127.0.0.1:18081/fixture/stage/1
curl -fsS http://127.0.0.1:8000/prediction/latest
curl -fsS -X POST http://127.0.0.1:18081/fixture/stage/2
curl -fsS http://127.0.0.1:18081/fixture/receipts
curl -fsS -X POST http://127.0.0.1:18081/fixture/stage/4
```

Allow the poller to acknowledge each stage before releasing the next. The first OPEN is valid, the second has a null close, and FINISHED repairs it and exposes the final outcome. Always use a fresh evidence volume or new fixture identity when repeating the same event IDs. The root Compose configuration intentionally has no simulator.

To reproduce historical drift and the subsequent candidate gate using the two pulled NVDA snapshots, install the pinned app dependencies into an isolated Python 3.12 environment and run:

```sh
uv venv --python 3.12 .venv
uv pip sync --python .venv/bin/python requirements-app.lock
PYTHONPATH=. .venv/bin/python scripts/verify-historical-drift.py --run-dir reports/drift-$(date -u +%Y%m%dT%H%M%S)
```

The script exercises the student listener against an in-process simulator using real historical bars. It never contacts the instructor or Slack. The application suite additionally uses a controlled shift to demonstrate a passing candidate and verifies that subsequent submitted forecasts carry its hash.

`/health` reports process liveness, `/ready` reports usable serving state, and `/prediction/latest` reports the latest attempted payload or HTTP 404. `/agent/status` reports OFFLINE or STARTING until replay observes WAITING, OPEN, CLOSED or FINISHED. Its `last_action` uses the assignment action enum. Prometheus scrapes `/metrics`. SQLite stores attempts, immutable outbound payloads, labels, and evidence. A separate sender retries operational evidence and a separate worker fits retraining candidates. Stop the stack with `docker compose down` to keep its data volumes for recovery.

## Evidence and limits

Copy local evidence with `docker compose cp app:/evidence/. evidence/runtime/`. The copied directory contains JSONL files, raw snapshots, SQLite state, serving manifests, and model artifacts. MLflow artifacts are in the tracking volume. Keep raw replay evidence private and provide instructor access through the authorized assessment channel. [Evidence index](evidence/README.md) and [decisions](DECISIONS.md) describe the reproducibility and operational policy.

CI runs on the repository-scoped GitHub runner. Start it in WSL with `bash scripts/setup-ci-runner.sh`. Successful main and release builds publish the tested image to private GHCR with the full commit SHA tag. The runner must remain online for new pushes to execute.

This model supports simulated research. Historical performance is weak, a clean prediction can be wrong, and an unavailable or invalid snapshot can prevent a forecast. Recent data and outcomes are limited, especially early in replay. A prediction is an estimate, and returns are not guaranteed.

## Optional Airflow release audit

With the default Compose stack healthy and both snapshots pulled, run:

```sh
python3 scripts/configure.py
docker compose -f compose.airflow.yml -f compose.airflow.nvda.yaml up -d
docker compose -f compose.airflow.yml -f compose.airflow.nvda.yaml exec -T airflow airflow dags test nvda_release_audit
```

The DAG verifies both data snapshots, checks the running API and metric names, then finds the serving model's finished MLflow run and lineage. Airflow is an optional verification workflow. The API's autonomous replay worker owns retraining and promotion.

## Kubernetes bonus

With `kind`, `kubectl`, and the Docker CLI installed locally, pull DVC data and run:

```sh
docker build -t nvda-market:k8s .
bash scripts/verify-kubernetes.sh
```

The script uses a kind cluster named `nvda-bonus` by default and creates the `nvda-bonus` namespace. Set `NVDA_KIND_CLUSTER` to reuse a local kind cluster. It deploys the real student API with probes, scales it from one to two replicas, inspects both replicas, and prints the Service endpoints. Replicas run offline and cannot start extra replay listeners. For a browser/API client, run `kind export kubeconfig --name nvda-bonus` and `kubectl --context kind-nvda-bonus -n nvda-bonus port-forward service/nvda-inspection 18000:8000`, using your cluster name in both commands. The Compose deployment remains authoritative for replay and persistent grading evidence.

## Temporary instructor host

The optional EC2 deployment uses the same Compose API with an HTTPS gateway. The [published inspection URL](https://nvda-32-236-233-113.sslip.io/docs) is password-protected and time-limited. Share the username and password privately. The evaluator can call the five student endpoints. MLflow, Grafana, Prometheus and Alertmanager remain on the instance's loopback interfaces.

Only the normalized NVDA CSV is on the host's encrypted private disk. The hosted app starts in offline mode and logs real training. When the instructor supplies replay credentials, update the private remote `.env` and recreate the app service. Export grading evidence before the scheduled EC2 termination because the root volume is deleted automatically. `aws/verify-course-host.sh` verifies authenticated readiness, the data hash and the termination schedule. The launch script is limited to the authorized project and Free plan.

### Hosted POST destination

The hosted landing page opens directly to model readiness and API links.
The optional `/destination-demo` page lets any visitor enter an HTTPS API URL
and send two labeled sample POSTs from their browser. The receiver must allow the
site origin and the JSON Content-Type header in CORS. The URL is stored in the
visitor's browser. To change the
shared forwarding destination, open the private settings link created by
the deployment script at `secrets/ec2-destination-link.txt`. The link opens
the same dialog with saving enabled. Paste a public HTTPS API base URL. The service sends copies of newly accepted replay
requests to that base plus `/v1/predictions` and `/v1/agent-events`. Receivers
should accept JSON and use the stable `Idempotency-Key` header for retries.
Original replay traffic still goes to the instructor API with its own credentials.
The course host runs offline until a replay is deliberately configured, so its
destination page can be configured before any prediction traffic exists.

The owner can update or pause forwarding from the same page. The course stack
uses `aws/compose.destination.yaml` and `bash aws/deploy-course-destination.sh`
to install the public prompt. The application inspection endpoints retain
their HTTPS login. The pre-change gateway configuration is kept at
`/opt/nvda-course/Caddyfile.before-direct-inspection`.

The public HTTP health probe at `http://32.236.233.113:80/health` supports
GET and HEAD without credentials and reflects the running API's health.
Other paths on TCP 80 redirect to HTTPS. The owner can install this probe
with `bash aws/enable-course-http-health.sh` from the existing course setup.
The pre-change gateway configuration is kept as `Caddyfile.before-http-health`.


### Instructor replay inspection

`GET /market/status` reports the observed phase, event, server-supplied next
session and current/previous completed OHLCV bars after snapshot validation.
An invalid snapshot reports its quality error without presenting its bars as
valid. Offline mode has no instructor session. Grafana includes a volume
skewness plot alongside the existing drift state and retraining outcomes.
See [policy decisions](DECISIONS.md) for the reference and promotion rules.
