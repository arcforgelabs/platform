#!/usr/bin/env bash
# Read-only renewal evidence for the deployed main seal token (platform#778).
# The fixed gateway wrapper supplies no options. The token stays in pipes
# and process memory. Do not renew it here: that would hide a failed renewer.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
need_root
need_tools ssh jq
[ "$#" = 0 ] || die "transit-check takes no arguments"

lookup="$(ssh -o BatchMode=yes "root@$OPENBAO_HOST" bash -s <<'REMOTE'
set -euo pipefail
# Read the actual deployed token, not the encrypted source's desired value.
. /etc/openbao/seal/transit.env
export BAO_TOKEN
fqdn="$(tailscale status --json | jq -er '.Self.DNSName | select(endswith(".")) | rtrimstr(".")')"
[[ "$fqdn" = prod-forge-openbao.* ]] || exit 1
export BAO_ADDR="https://prod-forge-openbao-unseal.${fqdn#*.}:8200"
# Keep secret fields on the main host. Only these fields cross SSH.
bao token lookup -format=json | jq -ce '.data | {
  creation_time, last_renewal_time, expire_time, ttl, period, orphan, policies
}'
REMOTE
)" || die "cannot check the deployed transit token; keep the main host running"

# Do not print API data until the fixed contract passes. Renewal after token
# creation and a positive TTL are evidence, not a future availability promise.
receipt="$(jq -ce '
  select(.policies == ["openbao-autounseal"] and .orphan == true and .period == 86400) |
  select((.ttl | type) == "number" and .ttl > 0) |
  select((.creation_time | type) == "number" and (.last_renewal_time | type) == "number") |
  select(.last_renewal_time > .creation_time and .last_renewal_time <= now) |
  select((.expire_time | type) == "string" and (.expire_time | length) > 0) |
  {creation_time, last_renewal_time, expire_time, ttl, period}
' <<<"$lookup")" || die "no valid renewal receipt; do not restart the main host"
unset lookup
printf '%s\n' "$receipt"
say "deployed transit token renewed after creation; no token was renewed or changed by this check"
