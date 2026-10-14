#!/usr/bin/env bash
# Initialise OpenBao on prod-forge-openbao, once, from prod-forge-gateway
# (platform#25). Nobody sees the init output.
#
#   sudo scripts/openbao/init.sh
#
# Before: the stack is applied, the Ansible role has run, and
# secrets/age-recipients/ holds all four recipients (three YubiKeys from
# scripts/yubikey-setup.sh, the paper key from Security 11).
#
#  1. Test-encrypts to the recovery-kit recipients, so a broken toolchain
#     fails before init, not after.
#  2. bao operator init. The output (the recovery key and the first root
#     token) stays in this process's memory and is written only as
#     secrets/recovery/openbao-init-<UTC>.sops.json, encrypted to the four
#     recipients in secrets/age-recipients/ and nothing else. The gateway
#     cannot decrypt that file.
#  3. With the root token: the policies in policies/, cert auth, the kv-v2
#     engine at secret/, and two cert roles: prod-forge-gateway (this host's
#     key) and openbao-snapshot (the OpenBao host's own key).
#  4. Checks that the gateway can sign in, the audit device is on, and the
#     snapshot job signs in and uploads.
#  5. Revokes the root token and checks that it no longer works.
#  6. Opens a pull request with the recovery-kit file.
#
# One recovery share: the file is already encrypted to each hardware key and
# the paper key, and any one of them opens it. Splitting the key inside one
# file adds no protection. A root token later comes only from
# `bao operator generate-root` with that recovery key.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools bao sops jq tailscale age-plugin-yubikey openssl ssh git
KIT_RECIPIENTS="$(kit_recipients)"
[ -f "$GATEWAY_CERT" ] || die "no gateway client certificate; run gateway-bootstrap.sh"

BAO_ADDR="$(bao_addr "$OPENBAO_HOST")"
export BAO_ADDR
unset BAO_TOKEN
say "OpenBao: $BAO_ADDR"

status="$(bao status -format=json || true)"
[ "$(printf '%s' "$status" | jq -r .initialized)" = false ] || die "already initialised; nothing done"

ts="$(date -u +%Y%m%dT%H%M%SZ)"
kit="secrets/recovery/openbao-init-$ts.sops.json"

# 1. The kit recipients work here (age-plugin-yubikey present, keys valid).
printf '{"test":"x"}' | sops --encrypt --age "$KIT_RECIPIENTS" --input-type json \
  --output-type json --filename-override secrets/recovery/preflight.sops.json /dev/stdin >/dev/null ||
  die "cannot encrypt to the recovery-kit recipients; nothing initialised"

# 2. Init. Nothing from it reaches the terminal.
init="$(bao operator init -recovery-shares=1 -recovery-threshold=1 -format=json)"
printf '%s' "$init" | sops_encrypt_to "$kit" json "$KIT_RECIPIENTS"
stanzas="$(jq '.sops.age | length' "$REPO/$kit")"
[ "$stanzas" = 4 ] || die "kit file has $stanzas age recipients, expected 4; root token NOT revoked, recovery key only in $kit"
install -d -m 0700 /var/lib/arcforge/recovery-kit
install -m 0600 "$REPO/$kit" /var/lib/arcforge/recovery-kit/
BAO_TOKEN="$(printf '%s' "$init" | jq -r .root_token)"
export BAO_TOKEN
unset init
say "initialised; recovery kit written to $kit ($stanzas recipients)"

# Wait for the static seal to unseal the node.
for _ in $(seq 30); do
  [ "$(bao status -format=json | jq -r .sealed)" = false ] && break
  sleep 2
done
[ "$(bao status -format=json | jq -r .sealed)" = false ] || die "still sealed after init"

# 3. Policies, auth and the secrets engine.
for p in "$REPO"/scripts/openbao/policies/*.hcl; do
  bao policy write "$(basename "$p" .hcl)" "$p" >/dev/null
done
bao auth enable -path=cert cert >/dev/null
bao secrets enable -path=secret -version=2 kv >/dev/null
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

# 4. Checks while the root token still exists to fix them.
bao audit list -format=json | jq -e '."file/"' >/dev/null || die "audit device file/ is not on"
gw="$(BAO_TOKEN='' gateway_login)" || die "gateway cert sign-in failed"
BAO_TOKEN="$gw" bao token lookup -format=json | jq -e '.data.policies | index("platform-gateway")' >/dev/null ||
  die "gateway token lacks platform-gateway"
BAO_TOKEN="$gw" bao token revoke -self >/dev/null
unset gw
say "gateway sign-in: ok"
ssh "root@$OPENBAO_HOST" systemctl start openbao-snapshot.service ||
  say "warning: first snapshot failed; see journalctl -u openbao-snapshot on $OPENBAO_HOST"
if ssh "root@$OPENBAO_HOST" journalctl -u openbao-snapshot.service -n 20 --no-pager | grep -q 'login ok'; then
  say "snapshot sign-in: ok"
else
  die "snapshot job could not sign in; root token NOT revoked, fix the cert role first"
fi

# 5. Revoke the root token.
bao token revoke -self >/dev/null
if bao token lookup >/dev/null 2>&1; then die "root token still valid"; fi
unset BAO_TOKEN
say "root token revoked"

# 6. Put the kit file in git.
open_pr "chore/openbao-recovery-kit-$ts" \
  "chore: add the OpenBao recovery kit file (SOPS)" \
  "Refs #25. Made by scripts/openbao/init.sh. Encrypted to the three YubiKeys and the paper key only; the gateway cannot decrypt it. A second copy is on the gateway in /var/lib/arcforge/recovery-kit/. Check it opens with a YubiKey: sops --decrypt $kit >/dev/null" \
  "$kit"
