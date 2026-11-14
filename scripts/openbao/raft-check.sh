#!/usr/bin/env bash
# Fixed read-only production cluster check, invoked by platform-openbao.
# No token in argv/stdout; only the peer table is printed on success.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
need_root
need_tools bao jq tailscale
[ "$#" = 0 ] || die "raft-check takes no arguments"
BAO_ADDR="$(bao_addr prod-forge-openbao)"
export BAO_ADDR
# Each voter must be listed at its own tailnet name (#1168): a loopback
# address works only while that voter leads, so failover would break.
suffix="${BAO_ADDR#https://prod-forge-openbao.}"
suffix="${suffix%:8200}"
BAO_TOKEN="$(gateway_login)"
export BAO_TOKEN
trap 'bao token revoke -self >/dev/null 2>&1 || true' EXIT
peers="$(bao operator raft list-peers -format=json)"
jq -e '
  .data.config.servers as $s |
  ($s | length) == 3 and
  ([$s[].node_id] | sort) == ["prod-forge-openbao", "prod-forge-openbao-2", "prod-forge-openbao-3"] and
  all($s[]; .voter == true) and
  ([$s[] | select(.leader == true)] | length) == 1
' <<<"$peers" >/dev/null || die "expected exactly three named Raft voters and one leader; nothing changed"
if ! jq -e --arg suffix "$suffix" '
  all(.data.config.servers[]; .address == (.node_id + "." + $suffix + ":8201"))
' <<<"$peers" >/dev/null; then
  jq -r '.data.config.servers[] | [.node_id, .address, .leader, .voter] | @tsv' <<<"$peers" >&2
  die "a voter is not listed at its own tailnet name on 8201 (#1168); failover is not safe; nothing changed"
fi
printf 'Node\tAddress\tLeader\tVoter\n'
jq -r '.data.config.servers[] | [.node_id, .address, .leader, .voter] | @tsv' <<<"$peers"
