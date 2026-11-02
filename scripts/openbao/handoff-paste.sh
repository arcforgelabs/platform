#!/usr/bin/env bash
# Paste the Claude link values into Claude's settings without showing them
# (platform#221, #531). Run on workstation-01, in the desktop session, after
# `sudo platform-openbao arc-keys <commit>` on the gateway:
#
#   BAO_ADDR=https://prod-forge-openbao.tail652898.ts.net:8200 scripts/openbao/handoff-paste.sh
#
# It signs in with staff-login.py (your YubiKey; group staff-approve), then
# puts one value at a time on the clipboard for exactly one paste (xclip
# -loops 1). Paste each into Project settings, Cloud environment, Network
# secrets, for team.arcforge.au. It prints names only. Then say "pasted":
# the gateway removes the copy (clear-handoff.sh). The copy is unreadable
# after 1 hour anyway.
set -euo pipefail
cd "$(dirname "$0")/../.."
[ -n "${BAO_ADDR:-}" ] || { echo "error: set BAO_ADDR" >&2; exit 1; }
for t in bao xclip python3; do
  command -v "$t" >/dev/null || { echo "error: missing tool: $t" >&2; exit 1; }
done
[ -n "${DISPLAY:-}" ] || { echo "error: run it in the desktop session (no DISPLAY)" >&2; exit 1; }

python3 scripts/openbao/staff-login.py
trap 'bao token revoke -self >/dev/null 2>&1 || true; xclip -selection clipboard </dev/null' EXIT

paste_once() {
  echo "Paste now: $2"
  bao kv get -mount=secret -field="$1" handoff/claude-link | tr -d '\n' | xclip -selection clipboard -loops 1
  echo "  pasted."
}
paste_once authorization "header Authorization (value starts with Bearer)"
paste_once cf_access_client_id "header CF-Access-Client-Id"
paste_once cf_access_client_secret "header CF-Access-Client-Secret"
echo "All three are pasted. Tell the thread \"pasted\", so the gateway removes the copy."
