#!/usr/bin/env bash
# Run OpenTofu for tofu/prod-forge-openbao on prod-forge-gateway. Until the
# GitOps runner and the R2 state bucket exist (platform#17), this is how the
# stack is planned and applied.
#
#   sudo scripts/tofu-openbao-gateway.sh <tofu args...>
#   sudo scripts/tofu-openbao-gateway.sh plan -out=tfplan
#
# Root only. It reads three root-only files and mounts them read-only into a
# pinned OpenTofu container; no secret goes in argv or the environment:
#   /etc/arcforge/secrets/tofu/state-passphrase           state encryption
#   /etc/arcforge/secrets/linode-provisioner-token        Linode API
#   /etc/arcforge/secrets/tailscale/gateway-authkeys-oauth  Tailscale auth keys
# and one public file: /root/.ssh/openbao-deploy.pub, the gateway's deploy key
# that the host's sshd accepts (no Tailscale SSH, security#11).
# The encrypted state lives in /var/lib/arcforge/tofu-state/prod-forge-openbao,
# outside every checkout, so a fresh copy of main finds it.
set -euo pipefail

IMAGE="ghcr.io/opentofu/opentofu@sha256:22cb52f6c5bf5c72a48a8f56d993d8df3e9462b1cdfb5db7e77143c87e8d159f" # 1.12.6
PASSPHRASE=/etc/arcforge/secrets/tofu/state-passphrase
LINODE=/etc/arcforge/secrets/linode-provisioner-token
TAILSCALE=/etc/arcforge/secrets/tailscale/gateway-authkeys-oauth
DEPLOY_PUB=/root/.ssh/openbao-deploy.pub
STATE=/var/lib/arcforge/tofu-state/prod-forge-openbao

[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
[ $# -ge 1 ] || { sed -n '2,17p' "$0" >&2; exit 2; }
stack="$(cd "$(dirname "$0")/../tofu/prod-forge-openbao" && pwd)"

for f in "$PASSPHRASE" "$LINODE" "$TAILSCALE"; do
  [ -f "$f" ] || { echo "missing: $f (see tofu/prod-forge-openbao/README.md)" >&2; exit 1; }
  mode="$(stat -c %a "$f")"
  case "$mode" in 400 | 600) ;; *) echo "$f must be 0600 or 0400, is $mode" >&2; exit 1 ;; esac
done
[ -f "$DEPLOY_PUB" ] || { echo "missing: $DEPLOY_PUB (see tofu/prod-forge-openbao/README.md)" >&2; exit 1; }
install -d -m 0700 "$STATE"

docker run --rm -i \
  -v "$stack:/stack" -w /stack \
  -v "$STATE:/state" \
  -v "$PASSPHRASE:/creds/state-passphrase:ro" \
  -v "$LINODE:/creds/linode-token:ro" \
  -v "$TAILSCALE:/creds/tailscale-oauth:ro" \
  -v "$DEPLOY_PUB:/creds/openbao-deploy.pub:ro" \
  -e TF_IN_AUTOMATION=1 \
  "$IMAGE" "$@"
