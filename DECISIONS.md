# Engineering decisions

This record explains the choices behind the submitted service, how they were
verified, and where the evidence limits the claims.

## 1. Data contract and model

**Decision.** Use the supplied price-adjustment basis and normalize development
data to NVDA only. Two DVC snapshots contain 1,000 and 1,259 rows. The private
repository packages the DVC objects so collaborators can retrieve them with
repository access. The source multi-stock CSV and private replay snapshots
stay outside Git.

**Why.** A completed exchange session is the unit of observation. NYSE calendar
validation distinguishes holidays from a missing session inside the replay
window. The service validates ordering, duplicate dates, OHLC consistency,
prices, and volume before using a snapshot. The label is one if the next valid
session closes higher and zero if it closes lower or ties. The label cannot
cross a missing session. The instructor API supplies the target date.

**Features.** One- and five-session returns, intraday range, rolling volatility,
and relative log volume are calculated from completed observations. Raw
volume skewness is a separate monitoring signal.

## 2. Evaluation and release model

Compare regularized logistic regression with shallow histogram gradient
boosting. Use expanding chronological folds and purge labels whose target
crosses into the validation period. Keep the final 20% of eligible history
for reporting. Brier loss is the main criterion because the endpoint delivers
a probability to its caller. Report accuracy, balanced accuracy, and coverage
alongside it.

| Historical check | Result |
|---|---|
| Full-data development selection | Tree Brier 0.24772. Logistic Brier 0.24796. |
| Original 250-session holdout | Tree Brier 0.25996. Causal baseline Brier 0.25078. |
| Holdout classification and coverage | Accuracy 0.508, balanced accuracy 0.47950, coverage 1.0. |
| Initial 1,000-row snapshot | Logistic Brier 0.24691. Baseline Brier 0.24684. |

The tree remains the archived grading artifact. Its small development
advantage did not transfer to the historical holdout. The artifact is pinned
by digest and a fixed inference example. [Model manifest](evidence/model-manifest.json)

A follow-up experiment used only the earlier 1,000-row snapshot, with
three disjoint chronological validation folds. Logistic regression beat the
tree in all three folds and the rolling baseline in two. In 19 sensitivity
windows, two challengers passed the 12-label gate and both lost to the fixed
incumbent on the following 12 labels. This supports caution about short
promotion gates. The experiment leaves the reported holdout intact and makes
no private replay skill claim. [Model study](evidence/model-sensitivity.json)

## 3. Replay and receipt integrity

**URL-only setup.** The written brief describes a token and session override.
The instructor's later clarification says only `MARKET_API_URL` will be
provided. The service therefore selects replay when the URL is set and
`DATA_MODE` is blank. It reads the session ID from the first valid
`GET /v1/session` response and scopes all pending payloads and receipts to
that session. Later mismatches stop delivery until the expected session
returns. Restarting discovers the session again before recovering its outbox.

**Compatibility.** When supplied, `SESSION_ID` acts as a pin and
`MARKET_API_TOKEN` enables bearer authentication. The ordinary URL-only
configuration sends no authorization header. Plain HTTP is supported for
tokenless instructor lab endpoints. Bearer tokens require HTTPS outside the
local mock. An explicit `DATA_MODE=offline` prevents replay traffic.

**Delivery.** Persist each exact prediction before POST, and keep the stored
payload and receipt together in SQLite. A timeout, transient failure, or lost
acknowledgement retries the identical request. A conflict or invalid request
records its disposition. The independent evidence sender keeps evidence
delivery out of the forecast deadline path. After `FINISHED`, only already
attempted predictions qualify for receipt recovery. Use the announced evidence
cutoff, or ten minutes after observed `FINISHED` when no cutoff was announced.
Unresolved acknowledgements are recorded at expiry.

**Data quality.** Archive the received snapshot before validation. Missing
values, duplicate sessions, or interior trading-session gaps produce
`INVALID_DATA` with drift `UNASSESSABLE`. The existing model stays deployed.
New training and promotion wait while snapshot quality is pending or invalid.
A later authoritative snapshot can repair prior bars.

## 4. Drift, retraining, and promotion

| Signal | Reference and threshold |
|---|---|
| Input distribution | KS tests on one-session returns, volatility, and relative log volume. Compare the last 25 complete vectors with up to 250 archived fitting observations. A feature flags when KS is at least 0.40 and p is at most 0.01. |
| Raw volume skewness | Compare adjusted Fisher-Pearson skewness over 25 sessions with the 5th to 95th percentile band of same-length reference windows. Require at least 100 reference volumes. Flag a score outside the band when its absolute difference from the reference median is at least 1.0. |
| Matured performance | Use up to 30 matured outcomes for the serving version, with a minimum of 12. Flag absolute mean probability error of at least 0.20 or Brier degradation of at least 0.08 above validation. |

Constant volume windows contribute a zero skew score. Older model manifests
reconstruct the reference through the original training cutoff. Overlapping
windows make these empirical alarms, and the quality gate controls promotion.
The skew test on the initial DVC snapshot recorded a score of 1.77 and no
alert. Injecting one volume spike in memory increased it to 5.00 and triggered
drift. [Volume-skew evidence](evidence/volume-skew-check.json)

A new actionable episode, its evidence, and the training job commit together.
The worker waits for both classes, at least 80 training rows, at least five
matured fitting rows from trigger day onward, and 12 later validation labels.
It fits on up to 160 recent rows. The candidate must improve Brier by at least
0.002 over the incumbent on the same validation rows. MLflow stores candidate
metrics and artifacts. A passing model is reloaded, hash-checked, and activated
through an atomic pointer. The prior verified artifact supports fallback.

The historical audit recorded one concrete rejection, with candidate Brier
0.2682 versus incumbent 0.2660. The controlled listener test exercises the
other path, including a blocked job, invalid snapshot, repaired input, and
a later forecast served with the promoted artifact.
[Historical audit](evidence/historical-nvda-drift.json) · [Lifecycle test](tests/test_lifecycle_replay.py)

## 5. Deployment, evidence, and corrections

| Choice | Rationale and verification |
|---|---|
| One Compose replay listener | Avoid duplicate forecasts from multiple workers. Keep SQLite, snapshots, the serving pointer, MLflow, and monitoring state on persistent volumes. |
| Self-hosted CI and private GHCR | Verify a clean DVC pull, dependencies, image tests, and cold readiness before publishing the same tested image by SHA. |
| Prometheus, Grafana, and Slack | Scrape runtime outcomes and skewness. Provision a matching dashboard. A labeled firing/resolved test verified the Slack route. |
| Optional Airflow and Kubernetes | Airflow checks the exact serving run and artifact. The Kubernetes bonus demonstrates probes and offline inspection scaling without additional replay listeners. |
| Direct instructor inspection | The hosted landing page shows readiness and endpoint links. The separate POST demo is for browser sample requests. The instructor's Market API URL belongs in the deployment environment. |

An earlier design put the POST destination prompt on the hosted landing page.
The instructor clarified that the evaluator should go straight to the student's
service and that the student configures the upstream URL. The landing page and
replay startup were updated accordingly. A separate CI permissions failure
showed that the host runner account could not read the built test package.
CI now keeps the image user and mounts explicit readable verification fixtures.

The [evidence index](evidence/README.md) distinguishes real historical data,
mock replay results, hosted verification, and experiments. Private replay
receipts and live grading scores depend on the instructor's session.
