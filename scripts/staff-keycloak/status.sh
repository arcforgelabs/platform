#!/usr/bin/env bash
# Shows why the staff Keycloak does or does not start. Read only. Run it on
# prod-forge-gateway, as root, inside the host's SSH window (the deploy key
# expires gateway_ssh_window_hours after the host plan):
#
#   scripts/staff-keycloak/status.sh
#
# Over normal SSH on the tailnet with the gateway's deploy key, it prints:
# cloud-init state, the keycloak, postgresql and cert units, the end of the
# keycloak journal, the end of the PostgreSQL log, memory and disk. Every
# line that sets a password or a secret (name = or name:) is dropped.
set -euo pipefail

HOST="${STAFF_KEYCLOAK_HOST:-prod-staff-keycloak}"
KEY="${STAFF_KEYCLOAK_SSH_KEY:-/root/.ssh/staff-keycloak-deploy}"
LINES="${STAFF_KEYCLOAK_LINES:-150}"

[ "$(id -u)" = 0 ] || { echo "run as root on prod-forge-gateway" >&2; exit 1; }
[[ "$LINES" =~ ^[0-9]{1,4}$ ]] || { echo "STAFF_KEYCLOAK_LINES is a number" >&2; exit 1; }

ssh -i "$KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=accept-new "root@$HOST" bash -s <<EOF | grep -viE '(pass(word)?|secret)[[:space:]]*[=:]'
cloud-init status --long; echo
for u in keycloak postgresql staff-keycloak-cert tailscaled; do
  echo "\$u: \$(systemctl is-active \$u.service) (restarts \$(systemctl show -p NRestarts --value \$u.service))"
done; echo
echo '--- keycloak journal'
journalctl -u keycloak.service -n $LINES --no-pager -o cat; echo
echo '--- postgresql log'
journalctl -u 'postgresql*' -n 30 --no-pager -o cat
tail -n 30 /var/log/postgresql/*.log 2>/dev/null; echo
echo '--- out-of-memory kills'
journalctl -k --no-pager -o cat | grep -i 'out of memory\|oom' | tail -n 5; echo
free -m; df -h /
EOF
