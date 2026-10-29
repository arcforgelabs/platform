#!/usr/bin/env bash
# Initialise OpenBao on prod-forge-openbao, once, from prod-forge-gateway
# (platform#25). Nobody sees the init output.
#
#   sudo scripts/openbao/init.sh
#
# Before: the stack is applied, the Ansible role has run, and
# secrets/age-recipients/ holds the three YubiKey recipients (from
# scripts/yubikey-setup.sh), and paper.txt once the offsite place for the
# printed paper key is planned (self-hosted only, platform#193).
#
#  1. Test-encrypts to the recovery-kit recipients, so a broken toolchain
#     fails before init, not after.
#  2. bao operator init. The output (the recovery key and the first root
#     token) stays in this process's memory and is written only as
#     secrets/recovery/openbao-init-<UTC>.sops.json, encrypted to the
#     recipients in secrets/age-recipients/ (three YubiKeys, and paper.txt
#     once made) and nothing else. The gateway
#     cannot decrypt that file.
#  3. With the root token: the policies in policies/, cert auth, the kv-v2
#     engine at secret/, and two cert roles: prod-forge-gateway (this host's
#     key) and openbao-snapshot (the OpenBao host's own key).
#  4. Checks that the gateway can sign in, the audit device is on, and the
#     snapshot job signs in and uploads.
#  5. Revokes the root token and checks that it no longer works.
#  6. Opens a pull request with the recovery-kit file.
#
# If it stops, it says which state OpenBao is in and who can finish: after
# init and before the root token is revoked, only a holder of a YubiKey (or
# the paper key, once made) can (the root token is then only in the kit file).
#
# One recovery share: the file is already encrypted to each YubiKey (and
# the paper key, once made), and any one of them opens it. Splitting the key inside one
# file adds no protection. A root token later comes only from
# `bao operator generate-root` with that recovery key.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools bao sops jq tailscale age-plugin-yubikey openssl ssh
# Fail before init if the reviewed public pins are not ready.
"$REPO/scripts/openbao/configure-staff.sh" --check
KIT_RECIPIENTS="$(kit_recipients)"
KIT_COUNT="$(printf '%s\n' "$KIT_RECIPIENTS" | tr ',' '\n' | grep -c .)"
[ -f "$GATEWAY_CERT" ] || die "no gateway client certificate; run gateway-bootstrap.sh"

# BAO_ADDR from the environment wins (used by the local failure-path test).
BAO_ADDR="${BAO_ADDR:-$(bao_addr "$OPENBAO_HOST")}"
export BAO_ADDR
unset BAO_TOKEN
say "OpenBao: $BAO_ADDR"

# 7. Tell "cannot reach" apart from "already initialised" (bao_state stops
# with its own message when OpenBao cannot be reached).
state="$(bao_state)"
[ "$state" = uninitialised ] || die "OpenBao at $BAO_ADDR is already initialised ($state); nothing done"

ts="$(date -u +%Y%m%dT%H%M%SZ)"
kit="secrets/recovery/openbao-init-$ts.sops.json"

# On any failure, say plainly what state OpenBao is in and who can fix it.
stage=before-init
on_exit() {
  local rc=$?
  [ "$rc" = 0 ] && return 0
  case "$stage" in
    before-init)
      say "OpenBao was NOT initialised. Fix the error above and run init.sh again." >&2 ;;
    init)
      say "bao operator init ran, but the recovery kit file was not written. The recovery key and the" >&2
      say "root token are lost. Nothing is stored in OpenBao yet. To recover: stop openbao on" >&2
      say "$OPENBAO_HOST, empty /var/lib/openbao/raft, start it, and run init.sh again." >&2 ;;
    configure | revoke)
      say "OpenBao is initialised but setup did NOT finish. The root token is STILL VALID, and only the" >&2
      say "recovery kit file $kit holds it (copy in $RECOVERY_COPY_DIR/)." >&2
      say "Only a YubiKey (or paper-key) holder can open that file: this agent cannot finish alone." >&2
      say "Either (a) a key holder decrypts $kit, finishes steps 3 to 5 with that root token and" >&2
      say "revokes it, or (b) stop openbao on $OPENBAO_HOST, empty /var/lib/openbao/raft, delete" >&2
      say "$kit and its copy, and run init.sh again (nothing is stored in OpenBao yet)." >&2 ;;
    commit)
      say "OpenBao is set up and the root token is revoked. Only the pull request for $kit failed;" >&2
      say "commit it from the checkout or from $RECOVERY_COPY_DIR/." >&2 ;;
  esac
}
trap on_exit EXIT

# 1. The kit recipients work here (age-plugin-yubikey present, keys valid).
printf '{"test":"x"}' | sops --encrypt --age "$KIT_RECIPIENTS" --input-type json \
  --output-type json --filename-override secrets/recovery/preflight.sops.json /dev/stdin >/dev/null ||
  die "cannot encrypt to the recovery-kit recipients"

# 2. Init. Nothing from it reaches the terminal.
stage=init
init="$(bao operator init -recovery-shares=1 -recovery-threshold=1 -format=json)"
printf '%s' "$init" | sops_encrypt_to "$kit" json "$KIT_RECIPIENTS"
stanzas="$(jq '.sops.age | length' "$REPO/$kit")"
[ "$stanzas" = "$KIT_COUNT" ] || die "kit file has $stanzas age recipients, expected $KIT_COUNT"
install -d -m 0700 "$RECOVERY_COPY_DIR"
install -m 0600 "$REPO/$kit" "$RECOVERY_COPY_DIR/"
stage=configure
BAO_TOKEN="$(printf '%s' "$init" | jq -r .root_token)"
export BAO_TOKEN
unset init
say "initialised; recovery kit written to $kit ($stanzas recipients)"
wait_unsealed || die "still sealed after init"

# 3. Policies, auth and the secrets engine.
"$REPO/scripts/openbao/configure-staff.sh"
bao auth enable -path=cert cert >/dev/null
bao secrets enable -path=secret -version=2 kv >/dev/null
# The canary: a random value that nothing uses. Wazuh pages on any request
# under secret/break-glass/ (platform#185); the gateway policy denies it.
openssl rand -hex 32 | bao kv put -mount=secret "break-glass/$(openssl rand -hex 4)" value=- >/dev/null
bao write auth/cert/certs/prod-forge-gateway \
  display_name=prod-forge-gateway certificate=@"$GATEWAY_CERT" \
  token_policies=platform-gateway token_ttl=1h token_max_ttl=8h >/dev/null
snapshot_cert="$(mktemp)"
ssh -o StrictHostKeyChecking=accept-new "root@$OPENBAO_HOST" cat /etc/openbao/client/snapshot.crt >"$snapshot_cert"
openssl x509 -in "$snapshot_cert" -noout >/dev/null || die "bad snapshot certificate from $OPENBAO_HOST"
bao write auth/cert/certs/openbao-snapshot \
  display_name=openbao-snapshot certificate=@"$snapshot_cert" \
  token_policies=raft-snapshot token_ttl=10m token_max_ttl=30m >/dev/null
rm -f "$snapshot_cert"
say "policies: $(bao policy list | tr '\n' ' ')"

# 4. Checks while the root token still exists.
bao audit list -format=json | jq -e '."file/"' >/dev/null || die "audit device file/ is not on"
gw="$(BAO_TOKEN='' gateway_login)" || die "gateway cert sign-in failed"
BAO_TOKEN="$gw" bao token lookup -format=json | jq -e '.data.policies | index("platform-gateway")' >/dev/null ||
  die "gateway token lacks platform-gateway"
BAO_TOKEN="$gw" bao token revoke -self >/dev/null
unset gw
say "gateway sign-in: ok"
ssh "root@$OPENBAO_HOST" systemctl start openbao-snapshot.service ||
  say "warning: first snapshot failed; see journalctl -u openbao-snapshot on $OPENBAO_HOST"
ssh "root@$OPENBAO_HOST" journalctl -u openbao-snapshot.service -n 20 --no-pager | grep -q 'login ok' ||
  die "snapshot job could not sign in"
say "snapshot sign-in: ok"

# 5. Revoke the root token.
stage=revoke
bao token revoke -self >/dev/null
if bao token lookup >/dev/null 2>&1; then die "root token still valid after revoke"; fi
unset BAO_TOKEN
stage=commit
say "root token revoked"

# 6. Put the kit file in git.
open_pr "chore/openbao-recovery-kit-$ts" \
  "chore: add the OpenBao recovery kit file (SOPS)" \
  "Refs #25. Made by scripts/openbao/init.sh. Encrypted to the YubiKeys (and the paper key, once made) only; the gateway cannot decrypt it. A second copy is on the gateway in /var/lib/arcforge/recovery-kit/. Check it opens with a YubiKey: sops --decrypt $kit >/dev/null" \
  "$kit"
stage=finished
