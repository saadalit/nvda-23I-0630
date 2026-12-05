#!/usr/bin/env bash
set -euo pipefail
checkout=$(mktemp -d)
git clone --quiet --no-local --single-branch --branch "$(git branch --show-current)" . "$checkout"
cd "$checkout"
test ! -e data/nvda.csv
test ! -e data/nvda-initial.csv
test ! -e .dvc/cache
if command -v dvc >/dev/null; then
    dvc pull
else
    uvx --from dvc==3.67.1 dvc pull
fi
sha256sum -c data/SHA256SUMS
printf 'Clean checkout verified at %s\n' "$checkout"
