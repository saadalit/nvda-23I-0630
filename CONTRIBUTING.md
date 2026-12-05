# Working from a private clone

Accept the GitHub invitation, clone `saadalit/nvda-23I-0630`, and work from Linux or WSL with Git, Docker Compose and `uv`. A contributor does not need the original multi-stock CSV, access to EC2, or the repo owner's local environments.

```sh
git switch main
git pull --ff-only
git switch -c task/describe-the-change
uvx --from dvc==3.67.1 dvc pull
sha256sum -c data/SHA256SUMS
test -f .env || cp .env.example .env
docker compose up --build -d
bash scripts/check-nvda-compose.sh
docker compose exec -T app python -m pytest -q -o cache_dir=/tmp/pytest_cache
```

Use focused commits, add observed checks and outstanding work to `progress.md`, then push the branch and open a pull request in the private repo. Same-repository pushes and pull requests run on the repo-owned self-hosted runner. A queued job can mean the runner is offline. An administrator starts or registers the runner with `bash scripts/setup-ci-runner.sh`. Contributors can run all checks locally with the commands above.

The default Compose startup is offline. Use the documented mock for replay features, including delayed labels, operational evidence, and retraining. The instructor supplies real replay credentials separately. Keep the private `.env`, Slack webhook, runtime snapshots, credentials, and model files out of Git.

See [snapshot maintenance](data/SNAPSHOTS.md) when changing versioned development data. Run [the historical drift audit](README.md#replay-and-operational-checks), the optional Airflow audit, or the Kubernetes check when changes affect those components. The private repository contains only the normalized NVDA snapshot objects.
