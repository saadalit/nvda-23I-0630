#!/usr/bin/env bash
set -euo pipefail
if [[ -n $(git ls-files -- .env 'secrets/*' 'data/*.csv' '.dvc/cache/*' 'evidence/runtime/*' 'instructions/*') ]]; then
    echo "A private local input is tracked" >&2
    exit 1
fi
if git grep -Iq -E 'hooks[.]slack[.]com/services/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+|BEGIN (RSA |OPENSSH |EC )?PRIVATE KEY-----|(^|[^A-Z0-9])(AKIA|ASIA)[A-Z0-9]{16}([^A-Z0-9]|$)' -- . ':!scripts/check-staged-secrets.py' ':!scripts/check-release-tree.sh'; then
    echo "Possible credential in tracked files" >&2
    exit 1
fi
