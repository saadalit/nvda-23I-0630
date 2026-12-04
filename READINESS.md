# Readiness — December 4, 2026

## Verified locally

| Area | Result | Evidence |
|---|---|---|
| WSL resources and Docker | PASS | 8 GB memory, 4 GB swap; daemon works after WSL restart |
| Python ML/API tools | PASS | 232 locked packages; imports, disposable scikit-learn fit/predict, FastAPI request |
| Offline reconstruction | PASS | Fresh main and drift environments installed from uv cache without network |
| MLflow | PASS | Run, parameter, metric and artifact logged; metadata and artifact retrieved after service restart |
| DVC | PASS | Disposable Git/DVC repository; push, delete local data/cache, pull restores data |
| Drift tooling | PASS | Synthetic Evidently report generated; pandas compatibility pinned |
| Prometheus/Alertmanager | PASS | Eight rules validated; rule firing/recovery unit test passes |
| Exporter integration | PASS | Temporary metrics fixture scraped; low-accuracy alert fired and cleared |
| Slack delivery | PASS | Labeled MLOpsSlackDeliveryTest firing and resolved notifications accepted; two completed Slack requests, zero failed requests |
| Grafana | PASS | Admin authentication, provisioned dashboard and Prometheus datasource health verified after restart |
| Windows browser access | PASS | Windows HTTP requests reach Grafana, MLflow, Prometheus and Alertmanager |
| Airflow | PASS | Healthy PostgreSQL/API, admin token obtained, authenticated DAG listing, disposable DAG completed successfully |
| Kubernetes | PASS | kind node Ready; Deployment/Service/ConfigMap/Secret applied, rollout and port-forward succeeded |
| Helm | PASS | Chart linted and installed; test deployment ready |
| Swarm | PASS | Two replicas, HTTP access, scale to three, forced rolling update converged; test stack removed |
| Terraform | PASS | AWS provider installed; `terraform validate` succeeds; no plan/apply executed |
| AWS authentication | PASS | Windows STS identity verified; WSL credential process returns the same identity |
| Agent Toolkit | PASS | 27 skills installed, catalog returned 136 entries, Codex MCP named profile verified |
| GitHub | PASS | Browser authentication verified; private preparation repository created; workflows kept manual |
| Config syntax | PASS | Python, shell, JSON, YAML and PowerShell launchers checked |
| VS Code in WSL | PASS | Linux server 1.149.0 installed; Python/Jupyter/Docker/YAML remote extensions listed successfully |
| AWS MCP protocol | PASS | Proxy 1.8.0 initialized and discovered eight tools using the configured profile; no resource tools invoked |

The core stack is running at localhost ports 3000, 5000, 9090 and 9093. Airflow and the Kubernetes node were tested and stopped to release memory; cached images and persistent storage remain ready. Earlier assignment containers/images/volumes were preserved.

## Remaining external actions and limits

- **Slack — COMPLETE:** webhook configured in ignored local files; firing and resolved delivery verified December 4. Evidence is in ignored `reports/slack-delivery-test.json`. Test alert resolved.
- **Codex MCP runtime — RESTART REQUIRED:** configuration, credentials and skill catalog are verified; restart Codex to load the new MCP connection. The optional automatic-update hook remains untrusted.
- **AWS deployment — NOT RUN:** zero out-of-pocket spending is required. No billable resources were launched. EC2 permissions, public inference and cloud teardown are untested; Terraform is preparation-only with its credit gate false.
- **Hosted CI — NOT RUN:** workflows are manual. Verify included Actions allowance before running them; publishing/deployment additionally require the activity application.
- **Actual ML system — ACTIVITY INPUT REQUIRED:** schema, target, actual endpoint, drift criteria and application code are not available yet. Model accuracy, ingestion, automatic retraining and redeployment cannot be verified beforehand.
- **Shared-chat reference — UNAVAILABLE:** the supplied URL returned only its title page; no additional conversation content could be read.

## Important operating notes

- Use `Start-Activity.ps1` from PowerShell, or keep a WSL terminal open while services run. WSL systemd services alone do not keep the distribution alive; the launcher creates a hidden keepalive process.
- Docker's multi-platform image store requires `docker save --platform linux/amd64` followed by `kind load image-archive` in this setup. The Kubernetes smoke script implements this workaround.
- Swarm routing-mesh verification uses Docker's bridge gateway from WSL. `localhost` routing to Swarm's published port did not work in mirrored networking; Compose localhost access is verified.
- Generated credentials remain in ignored local files. GitHub CLI uses a user-restricted local credential file in WSL because no OS keyring is available there.
- MCP proxy 2.0.0 has conflicting upstream dependency pins. The connection uses a tested 1.8.0 compatibility cutoff and managed Python 3.12; generated command/arguments remain unchanged. Reapply `Configure-AwsProxyCompatibility.ps1` after any toolkit regeneration, and retest before removing the cutoff.
- Only disposable infrastructure checks were created. Application and activity pipeline code were intentionally left for the actual specification.
