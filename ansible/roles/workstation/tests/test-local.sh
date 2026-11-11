#!/usr/bin/env bash
# Applies the recommended setup Linux jobs of the workstation role to THIS machine, twice,
# then audits it. Run only on a throwaway machine: a GitHub-hosted runner or a
# container. It renames the host, turns on ufw and writes /etc files.
#   sudo WORKSTATION_TEST_THROWAWAY=yes ansible/roles/workstation/tests/test-local.sh [ansible-playbook args]
set -euo pipefail
[ "${WORKSTATION_TEST_THROWAWAY:-}" = yes ] || { echo "refused: set WORKSTATION_TEST_THROWAWAY=yes on a throwaway machine" >&2; exit 2; }
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../../../.." && pwd)"
user="$(python3 -c 'import yaml,sys; print(yaml.safe_load(open(sys.argv[1]))["workstations"]["samuel-laptop"]["operator"])' "$repo/workstations/devices.yaml")"
id "$user" >/dev/null 2>&1 || useradd -m "$user"
# Ubuntu desktops have it; the apt module needs it for check mode.
dpkg -s python3-apt >/dev/null 2>&1 || apt-get install -y -qq python3-apt >/dev/null

# A container has no systemd-tmpfiles, and sshd -t needs this folder.
mkdir -p /run/sshd

cd "$repo/ansible"
# Each run prints its recap, or every failed task when it fails.
play() {
  local log="$1"; shift
  if ansible-playbook "$here/local.yml" "$@" > "$log"; then tail -3 "$log"; else
    grep -E -B2 -A12 '^(fatal|failed):' "$log" >&2 || cat "$log" >&2; tail -3 "$log" >&2; return 1; fi
}
play /tmp/workstation-check.log "$@" --check
play /tmp/workstation-apply-1.log "$@"
play /tmp/workstation-apply-2.log "$@"
# The second run changes nothing, except the hostname module where the
# container cannot hold a host name.
grep -Eq 'changed=0 ' /tmp/workstation-apply-2.log || { echo "FAIL: second apply changed something" >&2; exit 1; }

python3 -I "$repo/scripts/workstation/audit-linux" --home "/home/$user" > /tmp/workstation-audit.json
python3 -I "$repo/scripts/workstation/setup-check.py" --json --device samuel-laptop /tmp/workstation-audit.json > /tmp/workstation-check.json || true
python3 - <<'PY'
import json
rows = {r["control"]: r["result"] for r in json.load(open("/tmp/workstation-check.json"))["samuel-laptop"]}
import os
want = ["hostname", "ssh-no-passwords", "ssh-no-root", "firewall", "auto-updates", "dotfiles"]
if not os.path.isdir("/run/systemd/system"):
    # A container cannot hold a host name or run the ufw service.
    want = [c for c in want if c not in ("hostname", "firewall")]
bad = {c: rows[c] for c in want if rows[c] != "PASS"}
print("role-owned controls:", {c: rows[c] for c in want})
raise SystemExit(f"FAIL: {bad}" if bad else 0)
PY
test -x /usr/local/sbin/workstation-backup
bash -n /usr/local/sbin/workstation-backup
systemctl is-enabled workstation-backup.timer >/dev/null 2>&1 && { echo "FAIL: timer enabled with no key" >&2; exit 1; }
echo "OK: recommended setup jobs applied, idempotent, and the audit agrees"
