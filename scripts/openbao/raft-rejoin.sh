# shellcheck shell=bash
# Fixed #1168 repair, called by staff-setup.sh --raft-rejoin-main after the
# recovery-key ceremony. OpenBao writes a voter's Raft address only at init
# and at join, so main, first initialised alone, stays at 127.0.0.1:8201.
# This joins main again at its tailnet name:
#
#   1. Preflight (gateway token, read-only): three named voters, -2 and -3 at
#      their tailnet names, a snapshot upload in the last 2 hours. If main is
#      already at its tailnet name, stop: nothing to do.
#   2. With the root token: step main down if it leads, wait for a new
#      leader, remove-peer main there.
#   3. On main: stop OpenBao, MOVE its Raft folder aside (never delete), make
#      an empty one, start OpenBao. retry_join and the transit seal join it
#      again at the cluster_addr in its config.
#   4. Wait for three voters, each at its own tailnet name.
#
# Quorum stays at 2 of 3 throughout. A stop after step 2 leaves main out of
# the cluster and its old data in the moved folder; it prints what to
# reconcile and never puts the old data back by itself. The remote step runs
# under systemd-run, so a dropped SSH session cannot stop it half way.
#
# Local test only (test-raft-rejoin.py): OPENBAO_REJOIN_PEERS (node=api URL
# list), OPENBAO_REJOIN_ADDRS (node=cluster address list), OPENBAO_REJOIN_SUFFIX, OPENBAO_REJOIN_DATA, OPENBAO_REJOIN_SSH= and
# OPENBAO_REJOIN_SKIP_SNAPSHOT=1. sudo's env_reset drops these in production.
REJOIN_MAIN=prod-forge-openbao

rejoin_api() {
  local node="$1" pair
  if [ -n "${OPENBAO_REJOIN_PEERS:-}" ]; then
    for pair in $OPENBAO_REJOIN_PEERS; do
      [ "${pair%%=*}" = "$node" ] && { printf '%s' "${pair#*=}"; return; }
    done
    die "no test address for $node"
  fi
  bao_addr "$node"
}

rejoin_suffix() {
  if [ -n "${OPENBAO_REJOIN_SUFFIX:-}" ]; then printf '%s' "$OPENBAO_REJOIN_SUFFIX"; return; fi
  local addr
  addr="$(bao_addr "$REJOIN_MAIN")"
  addr="${addr#"https://$REJOIN_MAIN."}"
  printf '%s' "${addr%:8200}"
}

# Print the peer list (JSON) as seen by the node at $1.
rejoin_peers() {
  BAO_ADDR="$1" bao operator raft list-peers -format=json
}

# want <node> → the one address each voter must have.
rejoin_want() {
  local pair
  for pair in ${OPENBAO_REJOIN_ADDRS:-}; do
    [ "${pair%%=*}" = "$1" ] && { printf '%s' "${pair#*=}"; return; }
  done
  printf '%s.%s:8201' "$1" "$rejoin_suffix_value"
}

# all_at_want: stdin peers JSON; true when every voter is at its own address.
all_at_want() {
  local peers node
  peers="$(cat)"
  for node in prod-forge-openbao prod-forge-openbao-2 prod-forge-openbao-3; do
    jq -e --arg n "$node" --arg a "$(rejoin_want "$node")" \
      'any(.data.config.servers[]; .node_id == $n and .address == $a and .voter == true)' <<<"$peers" >/dev/null || return 1
  done
}

rejoin_preflight() {
  need_tools bao jq
  if [ -z "${OPENBAO_REJOIN_PEERS:-}" ]; then
    need_root
    need_tools ssh tailscale
  fi
  rejoin_suffix_value="$(rejoin_suffix)"
  [ -n "$rejoin_suffix_value" ] || die "no tailnet suffix; nothing done"
  rejoin_data="${OPENBAO_REJOIN_DATA:-/var/lib/openbao/raft}"
  rejoin_ssh="${OPENBAO_REJOIN_SSH-root@$REJOIN_MAIN}"
  local peers token
  if [ -z "${BAO_TOKEN:-}" ]; then
    token="$(BAO_ADDR="$(rejoin_api "$REJOIN_MAIN")" gateway_login)" || die "gateway sign-in failed; nothing done"
  else
    token="$BAO_TOKEN"
  fi
  peers="$(BAO_TOKEN="$token" rejoin_peers "$(rejoin_api "$REJOIN_MAIN")")" || die "cannot read the Raft peers; nothing done"
  [ -n "${BAO_TOKEN:-}" ] || BAO_TOKEN="$token" BAO_ADDR="$(rejoin_api "$REJOIN_MAIN")" bao token revoke -self >/dev/null 2>&1 || true
  unset token
  jq -e '
    .data.config.servers as $s |
    ($s | length) == 3 and
    ([$s[].node_id] | sort) == ["prod-forge-openbao", "prod-forge-openbao-2", "prod-forge-openbao-3"] and
    all($s[]; .voter == true) and
    ([$s[] | select(.leader == true)] | length) == 1
  ' <<<"$peers" >/dev/null || die "expected exactly three named Raft voters and one leader; nothing done"
  local node
  for node in prod-forge-openbao-2 prod-forge-openbao-3; do
    jq -e --arg n "$node" --arg a "$(rejoin_want "$node")" \
      'any(.data.config.servers[]; .node_id == $n and .address == $a)' <<<"$peers" >/dev/null ||
      die "$node is not at $(rejoin_want "$node"); this repair is for main only; nothing done"
  done
  if jq -e --arg a "$(rejoin_want "$REJOIN_MAIN")" \
      'any(.data.config.servers[]; .node_id == "prod-forge-openbao" and .address == $a)' <<<"$peers" >/dev/null; then
    rejoin_nothing=true
    say "main is already at $(rejoin_want "$REJOIN_MAIN"); nothing to do"
    return 0
  fi
  rejoin_nothing=false
  if [ "${OPENBAO_REJOIN_SKIP_SNAPSHOT:-}" != 1 ]; then
    "$REPO/scripts/openbao/snapshot-check.sh" main || die "no recent snapshot upload; take one first; nothing done"
  fi
  say "preflight ok: main is at $(jq -r '.data.config.servers[] | select(.node_id == "prod-forge-openbao") | .address' <<<"$peers"), the other two at their tailnet names"
}

# Print the node ID of the leader seen from the node at $1, or nothing.
rejoin_leader() {
  rejoin_peers "$1" 2>/dev/null | jq -r '.data.config.servers[] | select(.leader == true) | .node_id' 2>/dev/null || true
}

# Print the node that is the ACTIVE OpenBao node, not only the Raft leader:
# right after a step-down the Raft leader can still answer "local node not
# active". sys/leader needs no token.
rejoin_active() {
  local node
  for node in prod-forge-openbao-2 prod-forge-openbao-3; do
    if BAO_ADDR="$(rejoin_api "$node")" bao read -format=json sys/leader 2>/dev/null |
        jq -e '.data.is_self == true' >/dev/null 2>&1; then
      printf '%s' "$node"
      return 0
    fi
  done
}

rejoin_remote() {
  # One fixed command on main; the data path is quoted, nothing comes from a caller.
  local q
  q="$(printf '%q' "$rejoin_data")"
  local cmd="set -e; systemctl stop openbao; aside=$q.pre-1168-\$(date -u +%Y%m%dT%H%M%SZ); \
[ ! -e \"\$aside\" ]; mv $q \"\$aside\"; install -d -o openbao -g openbao -m 0700 $q; \
systemctl start openbao; echo \"moved aside: \$aside\""
  if [ -n "$rejoin_ssh" ]; then
    ssh -o BatchMode=yes "$rejoin_ssh" \
      "systemd-run --quiet --wait --pipe --collect --unit=openbao-rejoin-1168 bash -c $(printf '%q' "$cmd")"
  else
    bash -c "$cmd"
  fi
}

rejoin_change() {
  [ "$rejoin_nothing" = false ] || return 0
  local main_api leader peers
  main_api="$(rejoin_api "$REJOIN_MAIN")"
  leader="$(rejoin_leader "$main_api")"
  if [ "$leader" = "$REJOIN_MAIN" ]; then
    BAO_ADDR="$main_api" bao operator step-down >/dev/null || die "step-down failed; nothing changed"
    say "main stepped down"
  fi
  # Wait until another voter is the active node and main itself names it.
  leader=''
  for _ in $(seq 90); do
    leader="$(rejoin_active)"
    if [ -n "$leader" ] && [ "$(rejoin_leader "$main_api")" = "$leader" ]; then break; fi
    leader=''
    sleep 1
  done
  [ -n "$leader" ] || die "no other voter became active within 90 s; main is still a voter; nothing removed"
  say "leader: $leader"
  # From here every call, and the root token's revoke, goes to the leader.
  BAO_ADDR="$(rejoin_api "$leader")"
  export BAO_ADDR
  bao operator raft remove-peer "$REJOIN_MAIN" >/dev/null ||
    die "remove-peer failed; main is still a voter; nothing moved"
  say "main removed from the Raft configuration (2 voters keep quorum)"
  rejoin_remote || die "main is OUT of the cluster and the move or restart on main failed; reconcile on main (its old data folder is kept); do not run this again before that"
  # A joined node is a non-voter until autopilot promotes it (~10 s).
  for _ in $(seq 180); do
    peers="$(rejoin_peers "$(rejoin_api "$leader")" 2>/dev/null)" || peers=''
    if [ -n "$peers" ] && jq -e '.data.config.servers | length == 3' <<<"$peers" >/dev/null &&
        all_at_want <<<"$peers"; then
      say "main joined again: three voters, each at its tailnet name"
      jq -r '.data.config.servers[] | [.node_id, .address, .leader, .voter] | @tsv' <<<"$peers"
      return 0
    fi
    sleep 1
  done
  die "main did not come back as a voter at its tailnet name within 3 minutes; check openbao on main (old data kept)"
}

