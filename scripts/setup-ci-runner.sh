#!/usr/bin/env bash
set -euo pipefail
umask 077
export PATH="$HOME/.local/bin:$PATH"
repository=saadalit/nvda-23I-0630
runner_dir="$HOME/.local/share/nvda-actions-runner"
mkdir -p "$runner_dir"
cd "$runner_dir"
if [[ ! -f .runner ]]; then
    release=$(gh api repos/actions/runner/releases/latest)
    asset=$(jq -cr '.assets[] | select(.name | test("^actions-runner-linux-x64-.*[.]tar[.]gz$"))' <<< "$release")
    url=$(jq -r .browser_download_url <<< "$asset")
    checksum=$(jq -r '.digest | sub("^sha256:"; "")' <<< "$asset")
    [[ "$checksum" =~ ^[0-9a-f]{64}$ ]]
    curl -fLsS --retry 3 "$url" -o runner.tar.gz
    printf '%s  runner.tar.gz\n' "$checksum" | sha256sum --check
    tar xzf runner.tar.gz
    token=$(gh api --method POST "repos/$repository/actions/runners/registration-token" --jq .token)
    ./config.sh --unattended --url "https://github.com/$repository" --token "$token" \
        --name nvda-wsl --labels nvda-ci
    unset token
fi
umask 022
exec ./run.sh
