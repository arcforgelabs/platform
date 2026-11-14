#!/usr/bin/env bash
# Removes every standing way from prod-forge-gateway into the staff Keycloak
# (Samuel, 26 Oct 2026). Run it on prod-forge-gateway, as root, once, right
# after the first apply of tofu/staff-keycloak and inside the host's SSH
# window (gateway_ssh_window_hours):
#
#   sudo staff-keycloak-lock-down
#
# 1. kc_admin.py lock-down: refuses unless an enabled master admin has a
#    passkey, then deletes the bootstrap admin client `platform-tofu`.
# 2. Removes the bootstrap client lines from the host's keycloak.env (SSH).
# 3. Removes KEYCLOAK_CLIENT_ID and KEYCLOAK_CLIENT_SECRET from the gateway's
#    apply/staff-keycloak.env.
# 4. Shreds the gateway's SSH deploy key for the host.
#
# After this, each change needs admin-token.py (a YubiKey sign-in), and the
# only way onto the host is the Vultr console. Safe to run again.
set -euo pipefail
umask 077

HERE="$(cd "$(dirname "$0")" && pwd)"
# Installed by the gateway-runner role as /usr/local/sbin/staff-keycloak-*;
# from a checkout, the file next to this one.
# The tool shelf this file runs from (/opt/platform-tools/releases/<commit>),
# else /usr/local, so a job calls only the tools of its own shelf.
TOOLS=/usr/local
self="$(readlink -f "$0")"
case "$self" in
  /opt/platform-tools/releases/*/sbin/*)
    shelf="${self%/sbin/*}"
    [[ "${shelf#/opt/platform-tools/releases/}" =~ ^[0-9a-f]{40}$ ]] && TOOLS="$shelf" ;;
esac
KC_ADMIN="$TOOLS/sbin/staff-keycloak-admin"
[ -x "$KC_ADMIN" ] || KC_ADMIN="$HERE/kc_admin.py"
HOST="${STAFF_KEYCLOAK_HOST:-prod-staff-keycloak}"
KEY="${STAFF_KEYCLOAK_SSH_KEY:-/root/.ssh/staff-keycloak-deploy}"
ENV_FILE="${STAFF_KEYCLOAK_ENV:-/etc/arcforge/secrets/platform/apply/staff-keycloak.env}"

[ "$(id -u)" = 0 ] || { echo "run as root on prod-forge-gateway" >&2; exit 1; }

python3 "$KC_ADMIN" lock-down

if [ -f "$KEY" ]; then
  if ssh -i "$KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 "root@$HOST" \
    "sed -i '/^KC_BOOTSTRAP_ADMIN_CLIENT_/d' /etc/staff-keycloak/keycloak.env"; then
    echo "removed the bootstrap client lines from $HOST:/etc/staff-keycloak/keycloak.env"
  else
    echo "SSH to $HOST failed (window over?): remove the KC_BOOTSTRAP_ADMIN_CLIENT_ lines from the Vultr console" >&2
  fi
fi

if [ -f "$ENV_FILE" ]; then
  sed -i '/^KEYCLOAK_CLIENT_ID=/d; /^KEYCLOAK_CLIENT_SECRET=/d' "$ENV_FILE"
  echo "removed the bootstrap client from $ENV_FILE"
fi

for f in "$KEY" "$KEY.pub"; do
  [ -f "$f" ] && shred -u "$f" && echo "shredded $f"
done
echo "done: prod-forge-gateway holds no standing way into $HOST"
