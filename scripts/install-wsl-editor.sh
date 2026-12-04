#!/usr/bin/env bash
set -euo pipefail
server=''
for candidate in "$HOME"/.vscode-server/bin/*/bin/code-server; do
  if [ -x "$candidate" ]; then server=$candidate; fi
done
if [ -z "$server" ]; then
  echo 'Open this folder using code . from WSL to install VS Code Server first.' >&2
  exit 1
fi
"$server" --install-extension ms-python.python --install-extension ms-toolsai.jupyter --install-extension ms-azuretools.vscode-docker --install-extension redhat.vscode-yaml
