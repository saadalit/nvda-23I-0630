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

Compose starts offline when no Market API URL is set. Use the documented
mock for replay features, including delayed labels, operational evidence, and
retraining. The instructor supplies the Market API URL for live replay.
Keep the private `.env`, Slack webhook, raw replay snapshots, and runtime model
files out of Git.

See [snapshot maintenance](data/SNAPSHOTS.md) when changing versioned
development data. Run the [local replay rehearsal](README.md#rehearse-locally),
the [historical drift audit](scripts/verify-historical-drift.py), Airflow, or
the Kubernetes check when changes affect those components. The private
repository packages the normalized snapshots and the grading model as DVC
objects.

### Verify the exact archived grading model

After `dvc pull`, run this command from the repository root with an already built
NVDA release image. Set `NVDA_RELEASE_IMAGE` to your locally built tag or the
published image digest.

```sh
verification=$(mktemp -d)
cp --parents grading/model.joblib grading/manifest.json grading/verification.json \
  grading/verify.py requirements-app.lock data/nvda.csv "$verification"
chmod -R a+rX "$verification"
docker run --rm -v "$verification:/checkout:ro" --workdir /checkout \
  -e PYTHONPATH=/app "$NVDA_RELEASE_IMAGE" python grading/verify.py
```

The check verifies the artifact and canonical input SHA-256 and reproduces the
2018-02-07 probability. The original MLflow SQLite run
`4e8ec7bd441149418a19a2ba52a74e5f` logged the exact bytes in this package.
The separate Compose/Airflow run `70e1fd07f4ab4ef48931d6477cd0ca7e`
reported the same version, canonical input and cutoff. Both runs recorded
`working-tree` as code provenance. The SHA in `grading/verification.json`
identifies the subsequently audited source, and the dependency lock digest
identifies the verified inference environment.
