#!/usr/bin/env bash
# Set up staff and machine sign-in on the live OpenBao. Run on
# prod-forge-gateway by `platform-openbao staff <commit>`, with the recovery
# key on stdin. staff-ceremony.sh on a workstation with a YubiKey does that:
#
#   <recovery key> | sudo platform-openbao staff <commit>
#
#  1. Checks the pins offline and that OpenBao is unsealed.
#  2. Makes a root token with the recovery key and a one-time password.
#     OpenBao 2.5.3 and later turn the unauthenticated generate-root API off
#     by default, and the authenticated one needs a token with a policy that
#     nothing holds. So the openbao role keeps that API on one listener only:
#     plain HTTP on the OpenBao host's loopback (openbao_recovery_port), which
#     only root there can reach. This script calls it over the gateway's root
#     SSH to the host. A root token still needs the recovery key.
#  3. Runs configure-staff.sh with that token.
#     (--revoke-stray-root: revoke every OTHER root token instead, such as
#     one a stopped run left behind, #1216.)
#     (--admin-account: create and verify Samuel's dedicated userpass admin.)
#  4. Revokes the token and checks it no longer works. On a failure it
#     revokes the token, or cancels the unfinished generation.
#
# The key and the token stay in this process and in pipes; nothing secret is
# printed or put in an argument. Local test: BAO_ADDR, OPENBAO_RECOVERY_ADDR
# and OPENBAO_RECOVERY_SSH= (empty: call it here) from the environment.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
set +x

need_tools bao jq curl python3
mode=staff
case "$#:$*" in
  0:) ;;
  1:--gateway-role-only) mode=gateway_role ;;
  1:--runner-github-only) mode=runner_github ;;
  1:--runner-first) mode=runner_first ;;
  1:--workspace-install) mode=workspace; workspace_action=install ;;
  1:--workspace-withdraw) mode=workspace; workspace_action=withdraw ;;
  1:--drill-token-mint) mode=mint ;;
  1:--drill-token-revoke) mode=revoke ;;
  1:--revoke-stray-root) mode=strayroot ;;
  1:--admin-account) mode=admin ;;
  *) die "use staff-setup.sh with no arguments, or a fixed admin-account, gateway-role, runner-github, runner-first, drill-token or revoke-stray-root operation" ;;
esac
[ ! -t 0 ] || die "pipe the recovery key on stdin (scripts/openbao/staff-ceremony.sh); never type it"
workspace_step() {
  printf '%s' "$workspace_envelope" | python3 -I -B -c '
import sys
sys.path.insert(0, "scripts/openbao/workspace")
import attended
attended.main(sys.argv[1], sys.argv[2])' "$1" "$workspace_action" >/dev/null 2>&1
}
if [ "$mode" = workspace ]; then
  need_root
  [ -z "${BAO_ADDR:-}${BAO_TOKEN:-}${OPENBAO_RECOVERY_ADDR:-}${OPENBAO_RECOVERY_SSH:-}" ] ||
    die "unexpected Workspace environment"
  [ "$OPENBAO_HOST" = prod-forge-openbao ] || die "unexpected owner host"
  BAO_ADDR="$(bao_addr "$OPENBAO_HOST")"
  [ "$BAO_ADDR" = https://prod-forge-openbao.tail652898.ts.net:8200 ] || die "wrong cluster endpoint"
  IFS= read -r -n 32769 workspace_envelope || die "missing private Workspace order"
  [ "${#workspace_envelope}" -le 32768 ] || die "oversize Workspace order"
fi
pilot_step() {
  printf '%s' "$pilot_plan" | python3 -I -B -c '
import sys
sys.path.insert(0, "scripts/runner-canary")
import supervised_install
supervised_install.main(sys.argv[1])' "$1" >/dev/null 2>&1
}
if [ "$mode" = runner_first ]; then
  need_root
  [ -z "${BAO_ADDR:-}${BAO_TOKEN:-}${OPENBAO_RECOVERY_ADDR:-}${OPENBAO_RECOVERY_SSH:-}" ] ||
    die "unexpected owner environment"
  [ "$OPENBAO_HOST" = prod-forge-openbao ] || die "unexpected owner host"
  BAO_ADDR="$(bao_addr "$OPENBAO_HOST")"
  [ "$BAO_ADDR" = https://prod-forge-openbao.tail652898.ts.net:8200 ] || die "wrong cluster endpoint"
  export BAO_ADDR
  IFS= read -r -n 4097 pilot_plan || die "missing approved first grant plan"
  [ "${#pilot_plan}" -le 4096 ] && pilot_step check || die "first grant preflight refused"
fi
IFS= read -r key || true
[[ "$key" =~ ^[A-Za-z0-9+/]{20,}={0,2}$ ]] || die "stdin is not a base64 recovery key; nothing done"
if [ "$mode" = staff ]; then
  # A reviewed RoboForge withdrawal must cut access even when unrelated
  # staff JWT pins fail preflight; configure-staff runs cutoff first.
  if [ ! -f "$REPO/scripts/openbao/roboforge-withdrawn" ]; then
    "$REPO/scripts/openbao/configure-staff.sh" --check
  fi
elif [ "$mode" = gateway_role ]; then
  "$REPO/scripts/openbao/configure-staff.sh" --check
elif [ "$mode" = runner_github ]; then
  bash "$REPO/scripts/openbao/configure-runner-github.sh" --check
elif [ "$mode" = runner_first ]; then
  bash "$REPO/scripts/openbao/configure-staff.sh" --check
  bash "$REPO/scripts/openbao/configure-runner-github.sh" --check
elif [[ "$mode" = strayroot || "$mode" = workspace || "$mode" = admin ]]; then
  :
else
  . "$REPO/scripts/openbao/drill-token.sh"
  drill_token_preflight
fi

if [[ "$mode" = staff || "$mode" = gateway_role || "$mode" = runner_github || "$mode" = admin ]] && [ -z "${BAO_ADDR:-}" ]; then
  need_root
  BAO_ADDR="$(bao_addr "$OPENBAO_HOST")"
fi
if [ "$mode" = strayroot ] && [ -z "${BAO_ADDR:-}" ]; then
  need_root
  BAO_ADDR="$(bao_any_addr)"
fi
export BAO_ADDR
unset BAO_TOKEN
if [[ "$mode" = staff || "$mode" = gateway_role || "$mode" = runner_github || "$mode" = runner_first || "$mode" = workspace || "$mode" = strayroot || "$mode" = admin ]]; then
  RECOVERY_ADDR="${OPENBAO_RECOVERY_ADDR:-http://127.0.0.1:8210}"
  RECOVERY_SSH="${OPENBAO_RECOVERY_SSH-root@$OPENBAO_HOST}"
  recovery_ssh_args=(-o BatchMode=yes)
else
  RECOVERY_ADDR=http://127.0.0.1:8210
  RECOVERY_SSH=root@prod-forge-openbao-unseal
  recovery_ssh_args=(-i /root/.ssh/openbao-deploy -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes)
fi
# genroot <GET|PUT|DELETE> <attempt|update>: the request body comes on stdin.
genroot() {
  local cmd=(curl -sS --fail-with-body -X "$1" -H 'Content-Type: application/json'
    --data-binary @- "$RECOVERY_ADDR/v1/sys/generate-root/$2")
  [ "$1" = PUT ] || cmd=(curl -sS --fail-with-body -X "$1" "$RECOVERY_ADDR/v1/sys/generate-root/$2")
  if [ -n "$RECOVERY_SSH" ]; then
    ssh "${recovery_ssh_args[@]}" "$RECOVERY_SSH" "$(printf '%q ' "${cmd[@]}")"
  else
    "${cmd[@]}"
  fi
}

[ "$(bao_state)" = unsealed ] || die "OpenBao at $BAO_ADDR is not unsealed; nothing done"
genroot GET attempt </dev/null | jq -e '.started == false' >/dev/null ||
  die "cannot reach the recovery listener, or a root token generation is already open; find who started it before you cancel it"

# Only retry revoking this process's own token. A denied lookup alone cannot
# distinguish a lost reply from a refusal. Require a positive revoke receipt
# AND the pinned CLI's subsequent denial. This is not independent observation.
revoke_root() {
  local _ out rc
  local denied='^Error looking up token: Error making API request\.[[:space:]]+URL: GET (https?://[^/[:space:]]+)/v1/auth/token/lookup-self[[:space:]]+Code: 403\. Errors:[[:space:]]+\* permission denied$'
  [ -n "${BAO_TOKEN:-}" ] || return 1
  for _ in $(seq 15); do
    if bao token revoke -self >/dev/null 2>&1; then
      rc=0
      out="$(bao token lookup 2>&1 >/dev/null)" || rc=$?
      if [[ "$rc" = 2 && "$out" =~ $denied ]] && [[ "${BASH_REMATCH[1]}" = "${BAO_ADDR%/}" ]]; then
        return 0
      fi
      return 1
    fi
    sleep 2
  done
  return 1
}

# Revoke every root token but this run's own: a stopped run can leave one
# valid (#1216), and root tokens never expire. A revoke by accessor also
# revokes that token's child tokens. Accessors go on stdin, not argv. Prints
# display names, issue times and a count only.
stray_root_revoke() {
  local self list acc info err rc out n=0
  self="$(bao token lookup -format=json | jq -er .data.accessor)" || die "cannot read this run's own token"
  list="$(bao list -format=json auth/token/accessors | jq -er '.[]')" || die "cannot list the token accessors; nothing revoked"
  grep -qxF -- "$self" <<<"$list" || die "the accessor list does not hold this run's own token; nothing revoked"
  err="$(mktemp)"
  while IFS= read -r acc; do
    [ -n "$acc" ] && [ "$acc" != "$self" ] || continue
    if ! info="$(printf '%s' "$acc" | bao write -format=json auth/token/lookup-accessor accessor=- 2>"$err")"; then
      # A short-lived token can expire or go between the list and its lookup.
      grep -qE 'invalid accessor|bad token' "$err" && continue
      rm -f "$err"
      die "cannot look up a token accessor; stopped"
    fi
    rc=0
    jq -e '(.data.policies | type) == "array" and (.data.policies | index("root")) != null' <<<"$info" >/dev/null || rc=$?
    [ "$rc" = 1 ] && continue
    [ "$rc" = 0 ] || { rm -f "$err"; die "a token lookup answer is not readable; stopped"; }
    # lookup-accessor gives creation_time (Unix seconds); issue_time can be
    # absent, and printed "null" in Deploy #1236 job 4.
    out="$(jq -r '"\(.data.display_name) issued \(.data.issue_time // (.data.creation_time | if type == "number" then (try todate catch null) else null end) // "at an unknown time")"' <<<"$info")"
    printf '%s' "$acc" | bao write auth/token/revoke-accessor accessor=- >/dev/null 2>"$err" ||
      { rm -f "$err"; die "revoke of a stray root token ($out) failed"; }
    say "revoked a stray root token: $out"
    n=$((n + 1))
  done <<<"$list"
  rm -f "$err"
  say "stray root tokens revoked: $n"
}

stage=generate-pending
nonce=
on_exit() {
  local rc=$?
  case "$mode" in mint|revoke) drill_token_failure_cleanup "$rc" ;; esac
  if [[ "$stage" = generate || "$stage" = issuing ]]; then
    if [ "$stage" = issuing ]; then
      say "WARNING: root issuance uncertain; reconcile before any further recovery" >&2
    fi
    if genroot GET attempt </dev/null 2>/dev/null | jq -e --arg nonce "$nonce" ' .started == true and .nonce == $nonce' >/dev/null; then
      genroot DELETE attempt </dev/null >/dev/null 2>&1 ||
        say "WARNING: owned root generation could not be cancelled; reconcile its nonce" >&2
    fi
  elif [ "$stage" = root ]; then
    revoke_root || say "WARNING: revoke failed; a root token may still be valid until it is revoked" >&2
  fi
  [ "$rc" = 0 ] || say "recovery operation did NOT finish (stage $stage); check any cleanup warning above" >&2
}
trap on_exit EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if [ "$mode" = workspace ]; then
  workspace_step reserve || die "Workspace reservation refused"
  exec </dev/null >/dev/null 2>&1
fi
if [ "$mode" = runner_first ]; then
  pilot_step reserve || die "first grant reservation refused; reconcile before any recovery"
  # Keep a broken SSH output pipe from interrupting revocation. The parent
  # reports the unit exit code. The private journal records each phase.
  exec </dev/null >/dev/null 2>&1
fi

attempt="$(printf '{}' | genroot PUT attempt)"
nonce="$(jq -er '.nonce | select(type == "string" and length > 0)' <<<"$attempt")"
stage=generate
otp="$(jq -r .otp <<<"$attempt")"
unset attempt
stage=issuing
encoded="$(printf '%s' "$key" | jq -Rc --arg nonce "$nonce" '{key: ., nonce: $nonce}' | genroot PUT update |
  jq -r '.encoded_token // empty')" || true
unset key
[ -n "$encoded" ] || die "the recovery key did not finish the root token generation"
# Decode as OpenBao's sdk/helper/roottoken does: base64 (no padding), XOR
# with the one-time password. Both values arrive on stdin.
BAO_TOKEN="$(printf '%s\n%s\n' "$encoded" "$otp" | python3 -Ic '
import base64, sys
encoded, otp = sys.stdin.read().split()
raw = base64.b64decode(encoded + "=" * (-len(encoded) % 4))
print(bytes(a ^ b for a, b in zip(raw, otp.encode())).decode())')"
export BAO_TOKEN
stage=root
unset encoded otp
bao token lookup -format=json | jq -e '.data.policies == ["root"]' >/dev/null || die "the new token is not a root token"
say "root token made (it is revoked at the end of this run)"

if [ "$mode" = staff ]; then
  "$REPO/scripts/openbao/configure-staff.sh"
elif [ "$mode" = gateway_role ]; then
  "$REPO/scripts/openbao/configure-staff.sh" --gateway-role-only
elif [ "$mode" = runner_github ]; then
  bash "$REPO/scripts/openbao/configure-runner-github.sh"
elif [ "$mode" = admin ]; then
  bash "$REPO/scripts/openbao/named-admin.sh"
elif [ "$mode" = workspace ]; then
  workspace_step apply || die "Workspace uncertain. Reconcile, never replay."
  unset workspace_envelope
elif [ "$mode" = runner_first ]; then
  pilot_step install || die "first grant uncertain; reconcile the reservation and audit"
elif [ "$mode" = strayroot ]; then
  stray_root_revoke
else
  drill_token_change
fi

revoke_root || die "root token removal unconfirmed; reconcile before any further recovery"
unset BAO_TOKEN
stage=finished
case "$mode" in mint|revoke) drill_committed=true ;; esac
if [ "$mode" = staff ]; then
  say "root token revoked; staff and machine sign-in set up"
elif [ "$mode" = gateway_role ]; then
  say "root token revoked; dedicated gateway approval rule set up"
elif [ "$mode" = runner_github ]; then
  say "root token revoked; GitHub runner JWT mount verified"
elif [ "$mode" = admin ]; then
  say "root token revoked; named administrator login verified"
elif [ "$mode" = workspace ]; then
  say "Workspace owner session revoked. Verify independently."
elif [ "$mode" = runner_first ]; then
  pilot_step finish || die "first grant receipt incomplete; reconcile independently"
  say "first grant configured; self-revocation and denied lookup confirmed; verify independently before use"
elif [ "$mode" = strayroot ]; then
  say "root token revoked; stray root cleanup completed"
else
  say "root token revoked; drill token $mode complete"
fi
