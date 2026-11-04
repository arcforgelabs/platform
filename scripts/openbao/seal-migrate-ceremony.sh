#!/usr/bin/env bash
# Run on a staff workstation with one YubiKey plugged in, for the main
# OpenBao's seal move to the transit unseal box (platform#675):
#
#   scripts/openbao/seal-migrate-ceremony.sh main|<40-character commit on main>
#
# Opens the main recovery kit with the YubiKey (PIN and touch) and pipes only
# the recovery key to `sudo platform-openbao seal-migrate <commit>` on
# prod-forge-gateway. The key never reaches the screen, a file or an argument.
set -euo pipefail
cd "$(dirname "$0")/../.."

[ "$#" = 1 ] && [[ "$1" =~ ^(main|[0-9a-f]{40})$ ]] || { echo "use: $0 main|<40-character commit on main>" >&2; exit 2; }
kits=(secrets/recovery/openbao-init-*.sops.json)
[ "${#kits[@]}" = 1 ] && [ -f "${kits[0]}" ] || { echo "error: expected one recovery kit in secrets/recovery/" >&2; exit 1; }
# age-plugin-yubikey gives the identity of the key that is plugged in.
export SOPS_AGE_KEY_CMD="sh -c 'age-plugin-yubikey --identity | grep -m1 AGE-PLUGIN'"
echo "Type the YubiKey PIN, then TOUCH THE KEY when it blinks (about 15 seconds; a missed touch fails the decrypt)." >&2
sops --decrypt --extract '["recovery_keys_b64"][0]' "${kits[0]}" |
  ssh -T "${OPENBAO_GATEWAY:-prod-forge-gateway}" sudo -n platform-openbao seal-migrate "$1"
