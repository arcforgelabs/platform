#!/usr/bin/env bash
# Issue a machine's client certificate from pki-machines/.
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
if [ "$1" = prod-gw-c235hc-01 ]; then
  receipt="${PLATFORM_ROBOFORGE_ISSUE_RECEIPT:-}"
  [ "$receipt" = /var/lib/platform-customer-gateway/roboforge-issue.receipt ] ||
    die "RoboForge first issuance needs its fixed gateway receipt"
  # Own this lock at the actual writer, not only in the Ansible launcher.
  # The bao subprocess inherits fd 9 if its controller is interrupted.
  [ "$(stat -c '%u %a' /run/platform-tofu)" = '0 700' ] ||
    die "RoboForge issuer lock directory is not root-only"
  exec 9>>/run/platform-tofu/roboforge-issuer.lock
  flock -x -w 120 9 || die "RoboForge issuer or withdrawal is still active"
  [ ! -e /etc/arcforge/platform/roboforge-withdrawn ] &&
    [ ! -L /etc/arcforge/platform/roboforge-withdrawn ] ||
    die "RoboForge withdrawal is latched"
fi

BAO_ADDR="$(bao_any_addr)"
export BAO_ADDR
BAO_TOKEN="$(gateway_login)" || die "gateway sign-in to OpenBao failed"
export BAO_TOKEN
trap 'bao token revoke -self >/dev/null 2>&1 || true' EXIT
if [ "$1" = prod-gw-c235hc-01 ]; then
  # Keep a pending record before the single request: even if the response
  # is lost, a retry cannot silently issue a second credential.
  (set -o noclobber; printf 'pending %s\n' "$(date -u +%FT%TZ)" >"$receipt") ||
    die "RoboForge issuance already attempted; reconcile the receipt"
  sync -f "$receipt"
  issued="$(bao write -format=json "pki-machines/issue/$1" common_name="$1" ttl=15m)"
  serial="$(jq -er '.data.serial_number | select(test("^[[:xdigit:]]{2}(:[[:xdigit:]]{2})+$"))' <<<"$issued")"
  printf 'serial %s\n' "$serial" >>"$receipt"
  sync -f "$receipt"
  printf '%s' "$issued" | jq -e '.data | {certificate, private_key}'
else
  bao write -format=json "pki-machines/issue/$1" common_name="$1" |
    jq -e '.data | {certificate, private_key}'
fi
