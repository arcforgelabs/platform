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
printf 'Node\tAddress\tLeader\tVoter\n'
jq -r '.data.config.servers[] | [.node_id, .address, .leader, .voter] | @tsv' <<<"$peers"
