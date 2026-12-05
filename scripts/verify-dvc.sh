#!/usr/bin/env bash
set -euo pipefail
source_file=$(realpath "${1:-data/all_stocks_5yr.csv}")
work=$(mktemp -d)
mkdir -p "$work/data"
git archive HEAD | tar -x -C "$work"
cd "$work"
git init -q
python -m src.data "$source_file" data/nvda-initial.csv --prefix 1000
python -m src.data "$source_file" data/nvda.csv
sha256sum --check <<'HASHES'
97f3e034be0f5deca56d32e47f10ab51bd24e6a5f8153ba2d6e28835e5484f24  data/nvda-initial.csv
7d6111d0d9ec78b6b310038e1a65dd78ac76769dde5d3c96e46cdef531e17d48  data/nvda.csv
HASHES
dvc commit -f data/nvda-initial.csv.dvc data/nvda.csv.dvc
git diff --no-index --exit-code <(printf '%s\n' a6181b943dfb39ad8afcdbbddb85365f 42b763422347afac23e5491c4f9b03a7) \
    <(sed -n 's/^- md5: //p' data/nvda-initial.csv.dvc data/nvda.csv.dvc)
printf 'Local DVC package and restored objects located at %s\n' "$work"
tar czf nvda-dvc-cache.tar.gz .dvc/cache
mv data/nvda.csv data/nvda.full.original
mv data/nvda-initial.csv data/nvda.initial.original
dvc checkout data/nvda-initial.csv.dvc data/nvda.csv.dvc
cmp data/nvda.csv data/nvda.full.original
cmp data/nvda-initial.csv data/nvda.initial.original
