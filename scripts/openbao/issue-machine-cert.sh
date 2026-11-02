#!/usr/bin/env bash
# Issue a machine's client certificate from pki-machines/ (platform#220).
# Run as root on prod-forge-gateway by ansible/roles/openbao-agent, only when
# the machine has no valid certificate:
#
#   scripts/openbao/issue-machine-cert.sh <machine name>
#
# Prints {certificate, private_key} as JSON on stdout, for the role's no_log
# task. The gateway signs in with its own certificate, and its token is
# revoked before the script ends. Later certificates come from the machine's
# own OpenBao Agent.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools bao jq tailscale
[ "$#" = 1 ] && [[ "$1" =~ ^[a-z0-9-]+$ ]] || die "use issue-machine-cert.sh <machine name>"
BAO_ADDR="$(bao_addr "$OPENBAO_HOST")"
export BAO_ADDR
BAO_TOKEN="$(gateway_login)" || die "gateway sign-in to OpenBao failed"
export BAO_TOKEN
trap 'bao token revoke -self >/dev/null 2>&1 || true' EXIT
bao write -format=json "pki-machines/issue/$1" common_name="$1" |
  jq -e '.data | {certificate, private_key}'
