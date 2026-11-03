#!/bin/bash
# Runs on the restore drill copy (drill.tf). Prints counts only: no user
# names, no emails, no key material. Output goes to serial port 1.
# The report is printed in one write at the end, so boot log lines on the
# same port do not split it; drill.tf reads from "people per realm" to the
# "result" line.
set -uo pipefail
q() { runuser -u postgres -- psql -d keycloak -At -F ' ' -c "$1" 2>&1; }

for i in $(seq 1 60); do
  runuser -u postgres -- pg_isready -q && break
  sleep 5
done
if ! runuser -u postgres -- pg_isready -q; then
  echo "people per realm: none"
  echo "result FAIL: PostgreSQL did not start"
  exit 0
fi
report() {
echo "people per realm (realm count):"
q "SELECT r.name, count(u.id) FROM realm r LEFT JOIN user_entity u ON u.realm_id = r.id AND u.service_account_client_link IS NULL GROUP BY r.name ORDER BY 1"
echo "credentials per realm and type (realm type count):"
q "SELECT r.name, c.type, count(*) FROM credential c JOIN user_entity u ON u.id = c.user_id JOIN realm r ON r.id = u.realm_id GROUP BY 1, 2 ORDER BY 1, 2"
echo "key providers per realm (realm name):"
q "SELECT r.name, c.name FROM component c JOIN realm r ON r.id = c.realm_id WHERE c.provider_type = 'org.keycloak.keys.KeyProvider' ORDER BY 1, 2"
newest="$(ls -1t /var/backups/staff-keycloak/keycloak-*.dump 2>/dev/null | head -n 1)"
if [ -n "$newest" ]; then
  echo "newest nightly dump: $(basename "$newest"), $(pg_restore --list "$newest" 2>/dev/null | grep -c 'TABLE DATA') tables"
else
  echo "newest nightly dump: none"
fi
# For step 2 (#599): the door plan needs Google's guest agent to run a startup script.
echo "google guest agent: $(systemctl is-enabled google-guest-agent.service 2>&1 | head -n 1)"
keys="$(q "SELECT count(*) FROM credential c JOIN user_entity u ON u.id = c.user_id JOIN realm r ON r.id = u.realm_id WHERE r.name = 'staff' AND c.type LIKE 'webauthn%'")"
if [ "${keys:-0}" -gt 0 ] 2>/dev/null; then echo "result PASS: $keys staff passkeys restored"; else echo "result FAIL: no staff passkeys in the copy"; fi
}
out="$(report)"
printf '%s\n' "$out"
