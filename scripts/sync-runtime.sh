#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
destination="$HOME/mlops-activity"
test "$PWD" != "$destination" || exit 0
mkdir -p "$destination"
rsync -a --exclude=.git --exclude=reports --exclude=.cache ./ "$destination/"
printf 'Runtime copied to %s. Run commands there.\n' "$destination"
