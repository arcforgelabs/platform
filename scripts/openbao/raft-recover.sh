#!/usr/bin/env bash
# Fixed outage repair for the production Raft cluster (#1216, #1168):
#
#   sudo platform-openbao raft-recover <commit on main>
#
# Why: main was initialised alone, so its Raft address is 127.0.0.1:8201.
# When -2 or -3 leads, it sends main's heartbeat to 127.0.0.1:8201, which is
# its OWN cluster port (the listener is on 0.0.0.0). It receives its own
# AppendEntries and drops to follower. So no voter but main can stay leader,
# and main cannot win again once the others' logs are ahead: no active node.
#
# This is OpenBao's documented "manual recovery using peers.json". It needs no
# token and no recovery key, and it deletes nothing:
#
#   1. Preflight, read-only: no voter is active (else stop: nothing to
#      repair), the transit unseal box is active, each voter has its Raft
#      data, no peers.json, and room for a copy.
#   2. Stop OpenBao on every voter (OPENBAO_NODES).
#   3. On each: COPY the Raft folder aside (cp -a, never moved or deleted),
#      then write raft/peers.json with every voter at its tailnet
#      names. OpenBao reads it once at start, applies it and deletes it.
#   4. Start them all (the others, then main), wait for one active node and
#      for every voter to unseal.
#   5. Wait for every voter, each at its own tailnet name, and one leader.
#
# A stop part way starts again each voter it stopped and prints what it did.
# A rerun resumes from a voter stopped with this step's peers.json. It never
# puts old data back by itself. The copies are named <data>.pre-recover-<time>.
# The run continues in a transient systemd unit, so a dropped SSH session
# cannot stop it half way.
#
# Local test only (test-raft-recover.py): OPENBAO_RECOVER_PEERS (node=api
# URL list), OPENBAO_RECOVER_ADDRS (node=cluster address list),
# OPENBAO_RECOVER_UNSEAL (URL), OPENBAO_RECOVER_DATA (%n is the node name),
# OPENBAO_RECOVER_SSH= (empty: run each node's command here, with
# OPENBAO_RECOVER_NODE set) and OPENBAO_RECOVER_WAIT (seconds per wait).
# sudo's env_reset drops these in production.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

[ "$#" = 0 ] || die "raft-recover takes no arguments"
# Every Raft voter (OPENBAO_NODES in lib.sh, main first), as raft-check expects.
read -r -a RECOVER_NODES <<<"$OPENBAO_NODES"
count="${#RECOVER_NODES[@]}"
need_tools jq curl bao
if [ -z "${OPENBAO_RECOVER_PEERS:-}" ]; then
  need_root
  need_tools ssh tailscale
  suffix="$(tailscale status --json | jq -r .MagicDNSSuffix)"
  [ -n "$suffix" ] && [ "$suffix" != null ] || die "no MagicDNS suffix; is tailscale up? nothing done"
fi
wait_s="${OPENBAO_RECOVER_WAIT:-180}"
ssh_user="${OPENBAO_RECOVER_SSH-root}"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"

pick() { # pick <list> <node>: the value for node in "node=value ..."
  local pair
  for pair in $1; do
    [ "${pair%%=*}" = "$2" ] && { printf '%s' "${pair#*=}"; return 0; }
  done
  die "no test value for $2"
}
api() { if [ -n "${OPENBAO_RECOVER_PEERS:-}" ]; then pick "$OPENBAO_RECOVER_PEERS" "$1"; else printf 'https://%s.%s:8200' "$1" "$suffix"; fi; }
want() { if [ -n "${OPENBAO_RECOVER_ADDRS:-}" ]; then pick "$OPENBAO_RECOVER_ADDRS" "$1"; else printf '%s.%s:8201' "$1" "$suffix"; fi; }
data_dir() { local d="${OPENBAO_RECOVER_DATA:-/var/lib/openbao/raft}"; printf '%s' "${d//%n/$1}"; }
unseal_url() { printf '%s' "${OPENBAO_RECOVER_UNSEAL:-https://prod-forge-openbao-unseal.${suffix:-}:8200}"; }

# on <node> <command>: one fixed command on that voter, as root.
on() {
  if [ -n "$ssh_user" ]; then
    ssh -o BatchMode=yes -o ConnectTimeout=10 "$ssh_user@$1" "$2"
  else
    OPENBAO_RECOVER_NODE="$1" bash -c "$2"
  fi
}

# health <url>: sys/health code. 200 active, 429 unsealed standby, 503
# sealed, 501 not initialised, 000 no answer. No token.
health() {
  curl --silent --output /dev/null --write-out '%{http_code}' --max-time 5 \
    ${BAO_CACERT:+--cacert "$BAO_CACERT"} "$1/v1/sys/health" || true
}

peers_json="$(for n in "${RECOVER_NODES[@]}"; do
  jq -nc --arg id "$n" --arg a "$(want "$n")" '{id: $id, address: $a, non_voter: false}'
done | jq -sc .)"

# A dropped SSH session must not stop this half way (all voters stopped). So
# the run is its own transient unit with one fixed name (systemd refuses a
# second one while it runs), writing to a root-only log file, never to the
# caller's terminal. The caller only follows that file.
if [ -z "${OPENBAO_RECOVER_PEERS:-}" ] && [ -z "${RAFT_RECOVER_LOG:-}" ]; then
  log="/var/log/openbao-raft-recover-$stamp.log"
  install -m 0600 /dev/null "$log"
  systemd-run --quiet --collect --unit=openbao-raft-recover \
    -p StandardOutput="append:$log" -p StandardError="append:$log" \
    --setenv=PATH="$PATH" --setenv=HOME=/root --setenv=LANG=C.UTF-8 --setenv=RAFT_RECOVER_LOG="$log" \
    /bin/bash "$(realpath "$0")" || die "could not start the unit openbao-raft-recover (is one running already?); nothing done"
  say "running as the unit openbao-raft-recover; log: $log (it goes on if this session drops)"
  tail -n +1 -f "$log" &
  follow=$!
  sleep 1
  while systemctl is-active --quiet openbao-raft-recover; do sleep 2; done
  sleep 1
  kill "$follow" 2>/dev/null || true
  rc="$(sed -n 's/^RAFT_RECOVER_EXIT=//p' "$log" | tail -n 1)"
  [ -n "$rc" ] || die "the unit ended with no exit line; read $log"
  exit "$rc"
fi

# Until the full handler below: the exit line for the caller.
trap 'echo "RAFT_RECOVER_EXIT=$?"' EXIT
q_peers="$(printf '%q' "$peers_json")"

# probe <node>: one word for the voter's state, read-only.
#   up      openbao running, raft.db there, no peers.json
#   down    openbao stopped, raft.db there, no peers.json
#   resume  openbao stopped, peers.json there and the same as ours (an
#           earlier run of this step stopped after writing it)
# Anything else stops the run with the reason.
probe() {
  local q
  q="$(printf '%q' "$(data_dir "$1")")"
  on "$1" "d=$q
[ -f \"\$d/raft/raft.db\" ] || { echo \"no \$d/raft/raft.db\" >&2; exit 4; }
for x in \"\$d\".pre-1168-*; do [ ! -e \"\$x\" ] || { echo \"\$x exists: a rejoin moved data; reconcile first\" >&2; exit 6; }; done
if systemctl is-active --quiet openbao; then run=up; else run=down; fi
if [ -e \"\$d/raft/peers.json\" ]; then
  [ \"\$run\" = down ] && [ \"\$(cat \"\$d/raft/peers.json\")\" = $q_peers ] || { echo \"\$d/raft/peers.json is there and not from a stopped run of this step\" >&2; exit 5; }
  echo resume; exit 0
fi
echo \$run"
}

# --- 1. Preflight: read-only -------------------------------------------------
declare -A state
for n in "${RECOVER_NODES[@]}"; do
  code="$(health "$(api "$n")")"
  st="$(probe "$n")" || die "$n failed the preflight (above); nothing done"
  state[$n]="$st"
  say "$n: sys/health $code, $st"
  case "$code:$st" in
    200:*) die "$n is ACTIVE: the cluster has a leader, so this repair is not for now; run raft-check; nothing done" ;;
    429:up | 000:down | 000:resume) ;;
    *) die "$n: sys/health $code with OpenBao $st; this repair needs each voter an unsealed standby (429) or stopped by this step; nothing done" ;;
  esac
done
# The voters unseal through the transit box when they start again.
q_unseal="$(printf '%q' "$(unseal_url)/v1/sys/health")"
for n in "${RECOVER_NODES[@]}"; do
  code="$(on "$n" "curl --silent --output /dev/null --write-out '%{http_code}' --max-time 5 $q_unseal || true")" || code=000
  [ "$code" = 200 ] || die "the transit unseal box answers $code to $n, not 200 (active): it could not unseal after a restart; nothing done"
done
say "unseal box: active, seen from all $count voters"
for n in "${RECOVER_NODES[@]}"; do
  [ "${state[$n]}" != resume ] || continue
  q="$(printf '%q' "$(data_dir "$n")")"
  on "$n" "set -e; d=$q; [ ! -e \"\$d.pre-recover-$stamp\" ] || { echo \"\$d.pre-recover-$stamp is already there\" >&2; exit 6; }
used=\$(du -sk \"\$d\" | cut -f1); free=\$(df -Pk \"\$(dirname \"\$d\")\" | awk 'NR==2 {print \$4}')
[ \"\$free\" -gt \$((used * 2 + 102400)) ] || { echo \"not enough disk for a copy: \$used KiB used, \$free KiB free\" >&2; exit 7; }
echo \"data \$used KiB, free \$free KiB\"" | sed "s/^/$n: /" ||
    die "$n failed the preflight (above); nothing done"
done
say "preflight ok: no active voter; $count voters to set at $(jq -r '[.[].address] | join(", ")' <<<"$peers_json")"

# --- 2-3. Stop, copy aside, write peers.json --------------------------------
stopped=()
copied=()
written=()
own_token=false
leader_api=''
# On a stop part way, start every voter this run holds stopped again: with
# or without peers.json, a running voter is no worse than before, and a
# rerun of this step resumes from a voter stopped with our peers.json. The
# last line is always RAFT_RECOVER_EXIT=<code>, for the caller.
# shellcheck disable=SC2329 # called by the EXIT trap
report() {
  local rc=$? n
  set +e
  if [ "$own_token" = true ]; then BAO_ADDR="$leader_api" bao token revoke -self >/dev/null 2>&1; fi
  if [ "$rc" != 0 ]; then
    for n in "${stopped[@]}"; do
      if on "$n" "systemctl start openbao" >/dev/null 2>&1; then say "$n: started again"; else say "$n: could NOT start again"; fi
    done
    say "recovery did NOT finish. Held stopped by this run: ${stopped[*]:-none}. Copies made: ${copied[*]:-none} (at <data>.pre-recover-$stamp). peers.json written on: ${written[*]:-none}."
    say "Nothing was deleted. Read the error above before you run this step again."
  fi
  say "RAFT_RECOVER_EXIT=$rc"
}
trap report EXIT

# Stop every voter, also one that probed down: a stop cancels a pending
# automatic restart, so nothing starts OpenBao during the copy.
for n in "${RECOVER_NODES[@]}"; do
  on "$n" "systemctl stop openbao; ! systemctl is-active --quiet openbao" ||
    die "OpenBao on $n did not stop"
  stopped+=("$n")
  say "$n: stopped"
done
for n in "${RECOVER_NODES[@]}"; do
  if [ "${state[$n]}" = resume ]; then
    say "$n: peers.json already in place from an earlier run"
    written+=("$n")
    continue
  fi
  q="$(printf '%q' "$(data_dir "$n")")"
  on "$n" "set -e; d=$q; cp -a \"\$d\" \"\$d.pre-recover-$stamp\"
echo \"copy kept: \$d.pre-recover-$stamp\"" | sed "s/^/$n: /" || die "the copy failed on $n"
  copied+=("$n")
  on "$n" "set -e; d=$q
printf '%s\n' $q_peers > \"\$d/raft/peers.json.new\"
chown --reference=\"\$d/raft/raft.db\" \"\$d/raft/peers.json.new\"; chmod 0600 \"\$d/raft/peers.json.new\"
mv \"\$d/raft/peers.json.new\" \"\$d/raft/peers.json\"" || die "writing peers.json failed on $n"
  written+=("$n")
done

# --- 4. Start them all: the others, then main -----------------------------------
# Raft's election rule keeps a voter with an older log (main) from winning.
for n in "${RECOVER_NODES[@]:1}" "${RECOVER_NODES[0]}"; do
  on "$n" "systemctl start openbao" || die "OpenBao on $n did not start"
  say "$n: started"
done
stopped=()
active=''
for _ in $(seq "$wait_s"); do
  for n in "${RECOVER_NODES[@]}"; do
    [ "$(health "$(api "$n")")" = 200 ] && { active="$n"; break 2; }
  done
  sleep 1
done
[ -n "$active" ] || die "no voter became active within $wait_s s after the restart"
say "active: $active"
for n in "${RECOVER_NODES[@]}"; do
  for _ in $(seq "$wait_s"); do
    code="$(health "$(api "$n")")"
    [ "$code" = 429 ] || [ "$code" = 200 ] && break
    sleep 1
  done
  [ "$code" = 429 ] || [ "$code" = 200 ] || die "$n did not unseal within $wait_s s (sys/health $code)"
done
say "all $count voters unsealed"

# --- 5. Three voters at their tailnet names ----------------------------------
leader_api="$(api "$active")"
if [ -z "${BAO_TOKEN:-}" ]; then
  BAO_TOKEN="$(BAO_ADDR="$leader_api" gateway_login)" || die "gateway sign-in failed after the restart"
  own_token=true
fi
export BAO_TOKEN
peers=''
for _ in $(seq "$wait_s"); do
  peers="$(BAO_ADDR="$leader_api" bao operator raft list-peers -format=json 2>/dev/null)" || peers=''
  if [ -n "$peers" ] && jq -e --argjson want "$peers_json" --argjson count "$count" '
      .data.config.servers as $s |
      ($s | length) == $count and ([$s[] | select(.leader == true)] | length) == 1 and
      all($want[]; . as $w | any($s[]; .node_id == $w.id and .address == $w.address and .voter == true))
    ' <<<"$peers" >/dev/null; then
    printf 'Node\tAddress\tLeader\tVoter\n'
    jq -r '.data.config.servers[] | [.node_id, .address, .leader, .voter] | @tsv' <<<"$peers"
    for n in "${RECOVER_NODES[@]}"; do
      q="$(printf '%q' "$(data_dir "$n")")"
      on "$n" "[ ! -e $q/raft/peers.json ]" || say "WARNING: $n still has raft/peers.json; OpenBao did not apply it"
    done
    say "recovered: $count voters, each at its tailnet name; one active node (#1216, #1168)"
    exit 0
  fi
  sleep 1
done
[ -z "$peers" ] || jq -r '.data.config.servers[] | [.node_id, .address, .leader, .voter] | @tsv' <<<"$peers" >&2
die "the peer table did not show $count voters at their tailnet names within $wait_s s"
