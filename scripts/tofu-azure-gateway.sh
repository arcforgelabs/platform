#!/usr/bin/env bash
# Run OpenTofu for an Azure stack on prod-forge-gateway, as the stack's
# service principal. Until the GitOps runner exists (platform#17), this is how
# an Azure stack is planned and applied.
#
#   sudo scripts/tofu-azure-gateway.sh <stack-dir> <tofu args...>
#   sudo scripts/tofu-azure-gateway.sh tofu/oce-canary/cluster plan -out=tfplan
#
# Root only: it reads the service principal's certificate from
# /etc/arcforge/secrets/azure/. The certificate is converted to PKCS#12 in a
# private directory under /run (tmpfs) for this run only and deleted on exit.
# OpenTofu runs in a pinned container; nothing is installed on the host.
set -euo pipefail

IMAGE="ghcr.io/opentofu/opentofu@sha256:22cb52f6c5bf5c72a48a8f56d993d8df3e9462b1cdfb5db7e77143c87e8d159f" # 1.12.6
SECRETS=/etc/arcforge/secrets/azure
APP=oce-canary-gateway

[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
[ $# -ge 2 ] || { sed -n '2,13p' "$0" >&2; exit 2; }
stack="$(cd "$1" && pwd)"
shift
[ -f "$SECRETS/$APP.pem" ] && [ -f "$SECRETS/$APP.json" ] || {
  echo "no service principal on this host; run infrastructure prepare_azure.py bootstrap first" >&2
  exit 1
}

read_id() { python3 -c "import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$SECRETS/$APP.json" "$1"; }
tenant="$(read_id tenant)"
client="$(read_id app_id)"
subscription="$(read_id subscription)"

creds="$(mktemp -d /run/tofu-azure.XXXXXX)"
trap 'rm -rf "$creds"' EXIT
chmod 0700 "$creds"
# Empty export password: the file lives only in this tmpfs directory for one run.
openssl pkcs12 -export -inkey "$SECRETS/$APP.pem" -in "$SECRETS/$APP.crt" \
  -out "$creds/sp.pfx" -passout pass: 2>/dev/null
chmod 0400 "$creds/sp.pfx"

docker run --rm -i \
  -v "$stack:/stack" -w /stack \
  -v "$creds:/creds:ro" \
  -e ARM_TENANT_ID="$tenant" \
  -e ARM_CLIENT_ID="$client" \
  -e ARM_SUBSCRIPTION_ID="$subscription" \
  -e ARM_CLIENT_CERTIFICATE_PATH=/creds/sp.pfx \
  -e ARM_CLIENT_CERTIFICATE_PASSWORD= \
  -e TF_IN_AUTOMATION=1 \
  "$IMAGE" "$@"
