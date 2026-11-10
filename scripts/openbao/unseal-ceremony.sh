#!/usr/bin/env bash
# Run on a staff workstation with one YubiKey plugged in, when the transit
# unseal box prod-forge-openbao-unseal has restarted (platform#675):
#
#   scripts/openbao/unseal-ceremony.sh <40-character commit on main>
#
# Opens the unseal box's recovery kit with the YubiKey (PIN and touch) and
# pipes only its one share to `sudo platform-openbao unseal-open <commit>` on
# prod-forge-gateway. The share never reaches the screen, a file or an argument.
set -euo pipefail
cd "$(dirname "$0")/../.."

[ "$#" = 1 ] && [[ "$1" =~ ^[0-9a-f]{40}$ ]] || { echo "use: $0 <40-character commit on main>" >&2; exit 2; }
kits=(secrets/recovery/openbao-unseal-init-*.sops.json)
[ "${#kits[@]}" = 1 ] && [ -f "${kits[0]}" ] || { echo "error: expected one unseal box recovery kit in secrets/recovery/" >&2; exit 1; }
export SOPS_AGE_KEY_CMD="sh -c 'age-plugin-yubikey --identity | grep -m1 AGE-PLUGIN'"
echo "Enter the YubiKey PIN. Then TOUCH THE KEY when it blinks. A missed touch can stop decryption." >&2
sops --decrypt --extract '["unseal_keys_b64"][0]' "${kits[0]}" |
  ssh -T "${OPENBAO_GATEWAY:-prod-forge-gateway}" sudo -n platform-openbao unseal-open "$1"
