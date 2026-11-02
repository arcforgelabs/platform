#!/usr/bin/env bash
# Set up staff and machine sign-in on the live OpenBao (platform#220). Run on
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
#  4. Revokes the token and checks it no longer works. On a failure it
#     revokes the token, or cancels the unfinished generation.
#
# The key and the token stay in this process and in pipes; nothing secret is
# printed or put in an argument. Local test: BAO_ADDR, OPENBAO_RECOVERY_ADDR
# and OPENBAO_RECOVERY_SSH= (empty: call it here) from the environment.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_tools bao jq curl python3
[ ! -t 0 ] || die "pipe the recovery key on stdin (scripts/openbao/staff-ceremony.sh); never type it"
IFS= read -r key || true
[[ "$key" =~ ^[A-Za-z0-9+/]{20,}={0,2}$ ]] || die "stdin is not a base64 recovery key; nothing done"
"$REPO/scripts/openbao/configure-staff.sh" --check

if [ -z "${BAO_ADDR:-}" ]; then
  need_root
  BAO_ADDR="$(bao_addr "$OPENBAO_HOST")"
fi
export BAO_ADDR
unset BAO_TOKEN
RECOVERY_ADDR="${OPENBAO_RECOVERY_ADDR:-http://127.0.0.1:8210}"
RECOVERY_SSH="${OPENBAO_RECOVERY_SSH-root@$OPENBAO_HOST}"
# genroot <GET|PUT|DELETE> <attempt|update>: the request body comes on stdin.
genroot() {
  local cmd=(curl -sS --fail-with-body -X "$1" -H 'Content-Type: application/json'
    --data-binary @- "$RECOVERY_ADDR/v1/sys/generate-root/$2")
  [ "$1" = PUT ] || cmd=(curl -sS --fail-with-body -X "$1" "$RECOVERY_ADDR/v1/sys/generate-root/$2")
  if [ -n "$RECOVERY_SSH" ]; then
    ssh -o BatchMode=yes "$RECOVERY_SSH" "$(printf '%q ' "${cmd[@]}")"
  else
    "${cmd[@]}"
  fi
}

[ "$(bao_state)" = unsealed ] || die "OpenBao at $BAO_ADDR is not unsealed; nothing done"
genroot GET attempt </dev/null | jq -e '.started == false' >/dev/null ||
  die "cannot reach the recovery listener, or a root token generation is already open; find who started it before you cancel it"

stage=generate
on_exit() {
  local rc=$?
  if [ "$stage" = generate ]; then
    genroot DELETE attempt </dev/null >/dev/null 2>&1 || true
  elif [ "$stage" = root ]; then
    bao token revoke -self >/dev/null 2>&1 || say "WARNING: revoke failed; a root token may still be valid until it is revoked" >&2
  fi
  [ "$rc" = 0 ] || say "staff setup did NOT finish (stage $stage); the root token is revoked or was never made" >&2
}
trap on_exit EXIT

attempt="$(printf '{}' | genroot PUT attempt)"
nonce="$(jq -r .nonce <<<"$attempt")"
otp="$(jq -r .otp <<<"$attempt")"
unset attempt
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

"$REPO/scripts/openbao/configure-staff.sh"

bao token revoke -self >/dev/null
if bao token lookup >/dev/null 2>&1; then die "root token still valid after revoke"; fi
unset BAO_TOKEN
stage=finished
say "root token revoked; staff and machine sign-in set up"
