#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
checkout=$(mktemp -d)
revision=$(git rev-parse HEAD)
git clone --quiet --no-local --no-checkout . "$checkout"
cd "$checkout"
git checkout --quiet --detach "$revision"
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
