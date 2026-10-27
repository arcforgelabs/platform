#!/usr/bin/env bash
# Copies the staff Keycloak's bootstrap admin client into the gateway's apply
# env file for tofu/staff-keycloak. Run it on prod-forge-gateway, as root,
# once after tofu/staff-keycloak-host is applied, inside the host's SSH window
# (the key expires gateway_ssh_window_hours after the plan):
#
#   scripts/staff-keycloak/fetch-admin-client.sh
#
# The host made the secret at first boot (cloud-init) and keeps it in
# /etc/staff-keycloak/keycloak.env. This reads that one line over normal SSH
# on the tailnet (not Tailscale SSH) with the gateway's deploy key, and
# writes KEYCLOAK_CLIENT_ID and KEYCLOAK_CLIENT_SECRET after the R2 keys that
# mint-token wrote. The secret goes from SSH stdout straight into the file;
# it is never printed and never in argv.
set -euo pipefail
umask 077

HOST="${STAFF_KEYCLOAK_HOST:-prod-staff-keycloak}"
KEY="${STAFF_KEYCLOAK_SSH_KEY:-/root/.ssh/staff-keycloak-deploy}"
ENV_FILE="${STAFF_KEYCLOAK_ENV:-/etc/arcforge/secrets/platform/apply/staff-keycloak.env}"

[ "$(id -u)" = 0 ] || { echo "run as root on prod-forge-gateway" >&2; exit 1; }
[ -f "$ENV_FILE" ] || { echo "$ENV_FILE missing: mint the R2 keys first (tofu/bootstrap README, Add a stack)" >&2; exit 1; }
if grep -q '^KEYCLOAK_CLIENT_SECRET=' "$ENV_FILE"; then
  echo "$ENV_FILE already holds KEYCLOAK_CLIENT_SECRET; nothing to do" >&2
  exit 0
fi

tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
ssh -i "$KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=accept-new "root@$HOST" \
  "grep -E '^KC_BOOTSTRAP_ADMIN_CLIENT_(ID|SECRET)=' /etc/staff-keycloak/keycloak.env" >"$tmp"

id_line="$(grep -c '^KC_BOOTSTRAP_ADMIN_CLIENT_ID=platform-tofu$' "$tmp" || true)"
sec_line="$(grep -cE '^KC_BOOTSTRAP_ADMIN_CLIENT_SECRET=[0-9a-f]{64}$' "$tmp" || true)"
if [ "$id_line" != 1 ] || [ "$sec_line" != 1 ]; then
  echo "unexpected content from $HOST; nothing written" >&2
  exit 1
fi
{
  echo "KEYCLOAK_CLIENT_ID=platform-tofu"
  sed -n 's/^KC_BOOTSTRAP_ADMIN_CLIENT_SECRET=/KEYCLOAK_CLIENT_SECRET=/p' "$tmp"
} >>"$ENV_FILE"
chmod 0600 "$ENV_FILE"
echo "wrote KEYCLOAK_CLIENT_ID and KEYCLOAK_CLIENT_SECRET to $ENV_FILE"
