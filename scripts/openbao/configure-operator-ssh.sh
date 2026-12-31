#!/usr/bin/env bash
# Root-token setup, called by configure-staff.sh. Never exports/rotates an existing CA.
# The signing policy cannot configure this mount or role. No provider calls.
. "$(dirname "$0")/lib.sh"
[ "$#" = 0 ] || die "use configure-operator-ssh.sh"
need_tools bao jq
[ -n "${BAO_TOKEN:-}" ] || die "requires the staff-setup root token"
roboforge_enabled=false
if [ ! -e "$REPO/scripts/openbao/roboforge-withdrawn" ] && roboforge_enrolled; then
  roboforge_enabled=true
fi
mounts="$(bao secrets list -format=json)"
if jq -e 'has("ssh-operators/")' <<<"$mounts" >/dev/null; then
  [ "$(jq -r '."ssh-operators/".type' <<<"$mounts")" = ssh ] || die "ssh-operators has the wrong engine type"
else
  bao secrets enable -path=ssh-operators ssh >/dev/null
  bao write ssh-operators/config/ca generate_signing_key=true key_type=ed25519 >/dev/null
fi
# Missing CA on an existing mount is a fault, not authority to replace trust.
public="$(bao read -field=public_key ssh-operators/config/ca)"
[[ "$public" =~ ^ssh-ed25519[[:space:]][A-Za-z0-9+/]+={0,3}$ ]] || die "existing operator CA is not Ed25519"
bao write ssh-operators/roles/openclaw @"$REPO/scripts/openbao/operator-ssh-role.json" >/dev/null
# Same stock constraints, distinct principal and signing path. Never alias Haven.
jq '.allowed_users = "aegis-platform-operator" | .default_user = "aegis-platform-operator"' \
  "$REPO/scripts/openbao/operator-ssh-role.json" | bao write ssh-operators/roles/aegis - >/dev/null
if [ "$roboforge_enabled" = true ]; then
  jq '.allowed_users = "roboforge-platform-operator" | .default_user = "roboforge-platform-operator"' \
    "$REPO/scripts/openbao/operator-ssh-role.json" | bao write ssh-operators/roles/roboforge - >/dev/null
fi
say "OpenClaw SSH role configured; CA private key stays in OpenBao"
