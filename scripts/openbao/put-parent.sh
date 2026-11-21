#!/usr/bin/env bash
# Put a new vendor parent key into OpenBao kv-admin/ from the clipboard.
# Run on workstation-01, in the desktop session, right
# after you copy the new key in the vendor console:
#
#   BAO_ADDR=https://prod-forge-openbao.tail652898.ts.net:8200 scripts/openbao/put-parent.sh cloudflare/master
#
# It signs in with staff-login.py (your YubiKey; group staff-write), puts the
# clipboard as field token of kv-admin/<name>, then clears the clipboard and
# revokes the token. Staff cannot read the key back. The value goes from
# xclip to bao on a pipe: never on the screen, in an argument or in a file.
# Only the names below are allowed; each has a row in docs/secrets/register.toml.
# twilio/parent is one line: <account SID>-<Main API key SID>-<key secret>
# (scripts/twilio/twilio-box).
# cloudflare/backup-minter is the standing backup minter (#812 Route A). It goes
# to secret/platform/cloudflare/backup-minter instead, where the gateway reads
# it with its machine certificate and no approval (mint-token backup-key).
set -euo pipefail
cd "$(dirname "$0")/../.."
case "${1:-}" in
  cloudflare/master|linode/parent|twilio/parent) mount=kv-admin path="$1" ;;
  cloudflare/backup-minter) mount=secret path="platform/$1" ;;
  *) echo "usage: put-parent.sh cloudflare/master|linode/parent|twilio/parent|cloudflare/backup-minter" >&2; exit 2 ;;
esac
[ -n "${BAO_ADDR:-}" ] || { echo "error: set BAO_ADDR" >&2; exit 1; }
for t in bao xclip python3; do
  command -v "$t" >/dev/null || { echo "error: missing tool: $t" >&2; exit 1; }
done
[ -n "${DISPLAY:-}" ] || { echo "error: run it in the desktop session (no DISPLAY)" >&2; exit 1; }
xclip -o -selection clipboard 2>/dev/null | grep -Eqx '[A-Za-z0-9_-]{20,200}' ||
  { echo "error: the clipboard does not hold one key; copy it again" >&2; exit 1; }

python3 scripts/openbao/staff-login.py
trap 'bao token revoke -self >/dev/null 2>&1 || true; xclip -selection clipboard </dev/null' EXIT
xclip -o -selection clipboard | tr -d '\n' | bao kv put -mount="$mount" "$path" token=- >/dev/null
echo "Put $mount/$path (field token). The clipboard is clear. Tell the thread \"put\"."
