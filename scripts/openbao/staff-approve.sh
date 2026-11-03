#!/usr/bin/env bash
# Approve one waiting read of a vendor parent key (platform#221, #244). Run on
# workstation-01 when a mint job on prod-forge-gateway prints its accessor:
#
#   BAO_ADDR=https://prod-forge-openbao.tail652898.ts.net:8200 scripts/openbao/staff-approve.sh <accessor>
#
# It signs in with staff-login.py (your YubiKey; group staff-approve), shows
# which path the request reads and when it was made, and approves only after
# you type yes. It sees no value. The approval lasts 5 minutes; the mint job
# reads once and then revokes its wrapping token.
set -euo pipefail
cd "$(dirname "$0")/../.."
accessor="${1:-}"
[[ "$accessor" =~ ^[A-Za-z0-9.]{8,64}$ ]] || { echo "usage: staff-approve.sh <accessor from the mint job>" >&2; exit 2; }
[ -n "${BAO_ADDR:-}" ] || { echo "error: set BAO_ADDR" >&2; exit 1; }
for t in bao jq python3; do
  command -v "$t" >/dev/null || { echo "error: missing tool: $t" >&2; exit 1; }
done

python3 scripts/openbao/staff-login.py
trap 'bao token revoke -self >/dev/null 2>&1 || true' EXIT
request="$(bao write -format=json sys/control-group/request accessor="$accessor")"
jq -r '.data | "Path:     \(.request_path)\nApproved: \(.approved)"' <<<"$request"
case "$(jq -r .data.request_path <<<"$request")" in
  kv-admin/data/*) ;;
  *) echo "error: this request is not a vendor parent key read; not approved" >&2; exit 1 ;;
esac
read -r -p "Approve this read? Type yes: " answer
[ "$answer" = yes ] || { echo "Not approved."; exit 1; }
bao write sys/control-group/authorize accessor="$accessor" >/dev/null
echo "Approved. The mint job reads the key once, within 5 minutes."
