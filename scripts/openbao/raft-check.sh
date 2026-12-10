#!/usr/bin/env bash
# Fixed read-only production cluster check, invoked by platform-openbao.
# No token in argv/stdout; only the peer table is printed on success.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
need_root
need_tools bao jq tailscale
# --addresses: the Raft playbook's guard before it restarts voters one at a
# time. It checks only that every listed voter is at its own tailnet name, so
# it also passes before the new voters have joined (#743). A leader move while
# a voter is listed at a loopback address stopped the vault on 14 Nov 2026
# (#1216, ansible/roles/openbao/README.md).
mode=full
case "$*" in
  "") ;;
  --addresses) mode=addresses ;;
  --members) mode=members ;;
  *) die "raft-check takes no arguments, --addresses, or --members" ;;
esac
if [ "$mode" = members ]; then
  need_tools curl
  BAO_ADDR="$(bao_any_addr)"
else
  BAO_ADDR="$(bao_addr prod-forge-openbao)"
fi
export BAO_ADDR
# Each voter must be listed at its own tailnet name (#1168): a loopback
# address works only while that voter leads, so failover would break.
suffix="${BAO_ADDR#https://}"
suffix="${suffix#*.}"
suffix="${suffix%:8200}"
BAO_TOKEN="$(gateway_login)"
export BAO_TOKEN
trap 'bao token revoke -self >/dev/null 2>&1 || true' EXIT
peers="$(bao operator raft list-peers -format=json)"
# The expected voters are OPENBAO_NODES (lib.sh), the one list every client uses.
expected="$(printf '%s
' $OPENBAO_NODES | jq -R . | jq -s 'sort')"
[ "$mode" != full ] || jq -e --argjson expected "$expected" '
  .data.config.servers as $s |
  ([$s[].node_id] | sort) == $expected and
  all($s[]; .voter == true) and
  ([$s[] | select(.leader == true)] | length) == 1
' <<<"$peers" >/dev/null || die "expected exactly the voters $OPENBAO_NODES and one leader; nothing changed"
if ! jq -e --arg suffix "$suffix" '
  all(.data.config.servers[]; .address == (.node_id + "." + $suffix + ":8201"))
' <<<"$peers" >/dev/null; then
  jq -r '.data.config.servers[] | [.node_id, .address, .leader, .voter] | @tsv' <<<"$peers" >&2
  die "a voter is not listed at its own tailnet name on 8201 (#1168); failover is not safe; nothing changed"
fi
if [ "$mode" != full ]; then
  jq -e '.data.config.servers | length > 0' <<<"$peers" >/dev/null || die "no Raft voter listed; nothing changed"
  if [ "$mode" = members ]; then
    jq -r '.data.config.servers[].node_id' <<<"$peers"
  else
    echo "every listed voter is at its own tailnet name"
  fi
  exit 0
fi
printf 'Node\tAddress\tLeader\tVoter\n'
jq -r '.data.config.servers[] | [.node_id, .address, .leader, .voter] | @tsv' <<<"$peers"
