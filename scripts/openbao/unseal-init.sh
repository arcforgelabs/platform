#!/usr/bin/env bash
# Initialise the transit unseal box prod-forge-openbao-unseal, once, from
# prod-forge-gateway (platform#675, #193 point 3). Nobody sees the init output.
#
#   sudo platform-openbao unseal-init <commit on main>
#
# Before: the stack has made the box, `platform-openbao unseal-playbook` has
# run, and the tailnet lets the gateway reach the box on 22 and 8200.
#
#  1. Test-encrypts to the recovery-kit recipients (the three YubiKeys, from
#     secrets/age-recipients/) and to the .sops.yaml rule for
#     secrets/openbao/, so a broken toolchain fails before init.
#  2. bao operator init with one Shamir share. The share and the first root
#     token stay in this process's memory and are written only as
#     secrets/recovery/openbao-unseal-init-<UTC>.sops.json, encrypted to the
#     YubiKeys. The gateway cannot decrypt it, so after a restart the unseal
#     box waits for Samuel (scripts/openbao/unseal-ceremony.sh).
#  3. Unseals with the share from memory.
#  4. With the root token: the snapshot cert role (the box's own key, policy
#     raft-snapshot), then unseal_configure (lib.sh): the transit engine, the
#     one key openbao-autounseal (not exportable, not deletable), its policy,
#     and one orphan periodic token for the main OpenBao. The token is written
#     only as secrets/openbao/transit-token.sops.yaml, to the .sops.yaml rule
#     (the gateway and the YubiKeys): the seal migration (#675 step 3) places
#     it on the main OpenBao.
#  5. Checks the audit device and that the token encrypts.
#  6. Revokes the root token and checks that it no longer works.
#  7. Leaves both files for the operator's pull request.
#  8. Runs the snapshot job once (the box's own certificate) and checks that
#     it signs in and uploads to R2. On a failure it prints the job's journal.
#
# If it stops, it says which state the box is in and who can finish.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools bao sops jq curl tailscale age-plugin-yubikey openssl ssh
KIT_RECIPIENTS="$(kit_recipients)"
KIT_COUNT="$(printf '%s\n' "$KIT_RECIPIENTS" | tr ',' '\n' | grep -c .)"
need_recipients

BAO_ADDR="${BAO_ADDR:-$(bao_addr "$UNSEAL_HOST")}"
export BAO_ADDR
unset BAO_TOKEN
say "unseal box: $BAO_ADDR"

state="$(bao_state)"
[ "$state" = uninitialised ] || die "the unseal box at $BAO_ADDR is already initialised ($state); nothing done"

ts="$(date -u +%Y%m%dT%H%M%SZ)"
kit="secrets/recovery/openbao-unseal-init-$ts.sops.json"
token_file="secrets/openbao/transit-token.sops.yaml"
[ ! -e "$REPO/$token_file" ] || die "$token_file is already in the repo; nothing done"

stage=before-init
on_exit() {
  local rc=$?
  [ "$rc" = 0 ] && return 0
  case "$stage" in
    before-init)
      say "The unseal box was NOT initialised. Fix the error above and run unseal-init again." >&2 ;;
    init)
      say "bao operator init ran, but the recovery kit file was not written. The share and the root" >&2
      say "token are lost. Nothing is stored yet. To recover: stop openbao on $UNSEAL_HOST, empty" >&2
      say "/var/lib/openbao/raft, start it, and run unseal-init again." >&2 ;;
    configure | revoke)
      say "The unseal box is initialised but setup did NOT finish. The root token is STILL VALID, and" >&2
      say "only the recovery kit file $kit holds it (copy in $RECOVERY_COPY_DIR/)." >&2
      say "Nothing uses the unseal box yet. The safe way back: stop openbao on $UNSEAL_HOST, empty" >&2
      say "/var/lib/openbao/raft, delete $kit, its copy and $token_file, and run unseal-init again." >&2 ;;
    publish)
      say "The unseal box is set up and the root token is revoked. Only the hand-over of $kit and" >&2
      say "$token_file failed; run platform-openbao publish for this commit." >&2 ;;
    snapshot)
      say "The unseal box is set up, the root token is revoked and both files are handed over." >&2
      say "Only the snapshot job failed; the journal lines above name the cause. Fix it (for" >&2
      say "example the openbao-unseal-r2-writer key) and run unseal-playbook again: nothing to undo." >&2 ;;
  esac
}
trap on_exit EXIT

# 1. Both sets of recipients work here.
printf '{"test":"x"}' | sops --encrypt --age "$KIT_RECIPIENTS" --input-type json \
  --output-type json --filename-override secrets/recovery/preflight.sops.json /dev/stdin >/dev/null ||
  die "cannot encrypt to the recovery-kit recipients"
printf 'test: x\n' | sops --encrypt --input-type yaml --output-type yaml \
  --filename-override secrets/openbao/preflight.sops.yaml /dev/stdin >/dev/null ||
  die "cannot encrypt to the .sops.yaml rule for secrets/openbao/"

# 2. Init with one share. Nothing from it reaches the terminal.
stage=init
init="$(bao operator init -key-shares=1 -key-threshold=1 -format=json)"
printf '%s' "$init" | sops_encrypt_to "$kit" json "$KIT_RECIPIENTS"
stanzas="$(jq '.sops.age | length' "$REPO/$kit")"
[ "$stanzas" = "$KIT_COUNT" ] || die "kit file has $stanzas age recipients, expected $KIT_COUNT"
install -d -m 0700 "$RECOVERY_COPY_DIR"
install -m 0600 "$REPO/$kit" "$RECOVERY_COPY_DIR/"
stage=configure
say "initialised; recovery kit written to $kit ($stanzas recipients)"

# 3. Unseal with the share from memory.
[ "$(jq -r '.unseal_keys_b64[0]' <<<"$init" | unseal_from_stdin)" = false ] || die "still sealed after the share"
BAO_TOKEN="$(jq -r .root_token <<<"$init")"
export BAO_TOKEN
unset init
say "unsealed"

# 4. The snapshot role, then the transit key, its policy and the token.
bao auth enable -path=cert cert >/dev/null
bao policy write raft-snapshot "$REPO/scripts/openbao/policies/raft-snapshot.hcl" >/dev/null
snapshot_cert="$(mktemp)"
unseal_ssh cat /etc/openbao/client/snapshot.crt >"$snapshot_cert"
openssl x509 -in "$snapshot_cert" -noout >/dev/null || die "bad snapshot certificate from $UNSEAL_HOST"
bao write auth/cert/certs/openbao-snapshot \
  display_name=openbao-snapshot certificate=@"$snapshot_cert" \
  token_policies=raft-snapshot token_ttl=10m token_max_ttl=30m >/dev/null
rm -f "$snapshot_cert"
transit_token="$(unseal_configure)"
printf 'token: %s\n' "$transit_token" | sops_encrypt_to "$token_file" yaml
say "transit key $UNSEAL_KEY_NAME and the main OpenBao's token written to $token_file"

# 5. Checks while the root token still exists.
bao audit list -format=json | jq -e '."file/"' >/dev/null || die "audit device file/ is not on"
BAO_TOKEN="$transit_token" bao write -field=ciphertext "transit/encrypt/$UNSEAL_KEY_NAME" plaintext=dGVzdA== >/dev/null ||
  die "the transit token cannot encrypt"
unset transit_token
say "transit token: encrypts"
# 6. Revoke the root token.
stage=revoke
bao token revoke -self >/dev/null
if bao token lookup >/dev/null 2>&1; then die "root token still valid after revoke"; fi
unset BAO_TOKEN
stage=publish
say "root token revoked"

# 7. Both files for the pull request.
open_pr "chore/openbao-unseal-kit-$ts" \
  "chore: add the unseal box recovery kit and the transit token (SOPS)" \
  "Refs #675. Made by scripts/openbao/unseal-init.sh. The kit is encrypted to the YubiKeys only; the token to the gateway and the YubiKeys." \
  "$kit" "$token_file"

# 8. The snapshot job, last: it signs in with the box's own certificate, not
# the root token, so a failure here leaves nothing to undo (4 Nov 2026: a
# failed upload before the revoke left a valid root token, Deploy #680).
stage=snapshot
unseal_snapshot_check
stage=finished
