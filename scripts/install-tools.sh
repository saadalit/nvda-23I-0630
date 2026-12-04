#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$HOME/.local/bin" "$HOME/.cache/mlops-install"
cd "$HOME/.cache/mlops-install"
fetch() { curl -C - --connect-timeout 20 --max-time 600 --retry 5 --retry-all-errors -fsSL "$1" -o "$2"; }
release() { curl --retry 3 -fsSL "https://api.github.com/repos/$1/releases/latest" | python3 -c 'import json,sys; print(json.load(sys.stdin)["tag_name"])'; }
KIND=v0.33.0
fetch "https://kind.sigs.k8s.io/dl/$KIND/kind-linux-amd64" kind
install -m755 kind "$HOME/.local/bin/kind"
KUBE=v1.37.3
fetch "https://dl.k8s.io/release/$KUBE/bin/linux/amd64/kubectl" kubectl
fetch "https://dl.k8s.io/release/$KUBE/bin/linux/amd64/kubectl.sha256" kubectl.sha256
echo "$(cat kubectl.sha256)  kubectl" | sha256sum -c -
install -m755 kubectl "$HOME/.local/bin/kubectl"
HELM=v4.3.2
fetch "https://get.helm.sh/helm-$HELM-linux-amd64.tar.gz" helm.tgz
tar xzf helm.tgz
install -m755 linux-amd64/helm "$HOME/.local/bin/helm"
GH=v2.106.1; GHNUM=${GH#v}
fetch "https://github.com/cli/cli/releases/download/$GH/gh_${GHNUM}_linux_amd64.tar.gz" gh.tgz
tar xzf gh.tgz
install -m755 "gh_${GHNUM}_linux_amd64/bin/gh" "$HOME/.local/bin/gh"
TF=1.17.3
fetch "https://releases.hashicorp.com/terraform/$TF/terraform_${TF}_linux_amd64.zip" terraform.zip
unzip -qo terraform.zip -d terraform-bin
install -m755 terraform-bin/terraform "$HOME/.local/bin/terraform"
fetch https://awscli.amazonaws.com/awscli-exe-linux-x86_64-2.43.2.zip awscliv2.zip
unzip -qo awscliv2.zip
./aws/install -i "$HOME/.local/aws-cli" -b "$HOME/.local/bin" --update
printf 'kind=%s\nkubectl=%s\nhelm=%s\ngh=%s\nterraform=%s\n' "$KIND" "$KUBE" "$HELM" "$GH" "$TF" > tool-versions.txt
