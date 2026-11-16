#!/usr/bin/env bash
# Gate check 2 of the OpenBao build: the audit log records a test read.
#
#   sudo scripts/openbao/gate-audit.sh
#
# On prod-forge-gateway: signs in as the gateway (cert auth), writes and reads
# secret/gate/audit-<UTC> (value "ok", not a secret), then counts the audit
# entries for that path on the OpenBao host and ships the log to R2.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools bao jq tailscale ssh
BAO_ADDR="$(bao_addr "$OPENBAO_HOST")"
export BAO_ADDR

path="gate/audit-$(date -u +%Y%m%dT%H%M%SZ)"
BAO_TOKEN="$(gateway_login)"
export BAO_TOKEN
trap 'bao token revoke -self >/dev/null 2>&1 || true' EXIT

bao kv put -mount=secret "$path" result=ok >/dev/null
value="$(bao kv get -mount=secret -field=result "$path")"
[ "$value" = ok ] || die "read back the wrong value"
say "wrote and read secret/$path"

# shellcheck disable=SC2029 # $path is meant to expand here, on the gateway.
reads="$(ssh "root@$OPENBAO_HOST" \
  "jq -c 'select(.request.path == \"secret/data/$path\" and .request.operation == \"read\")' /var/log/openbao/audit.log | wc -l")"
say "audit entries for the read of secret/data/$path: $reads"
[ "$reads" -ge 1 ] || die "the audit log has no entry for the test read"

ssh "root@$OPENBAO_HOST" systemctl start openbao-audit-ship.service
ssh "root@$OPENBAO_HOST" journalctl -u openbao-audit-ship.service -n 5 --no-pager -o cat | grep uploaded ||
  die "audit log not shipped to R2"
say "gate: audit log records the test read, and the log is in R2"
