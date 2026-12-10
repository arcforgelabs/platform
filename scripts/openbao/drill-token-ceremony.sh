#!/usr/bin/env bash
# One fixed operation; the unseal share goes through stdin, never an argument.
set -euo pipefail
set +x # never trace the in-memory unseal share
cd "$(dirname "$0")/../.."
[ "$#" = 2 ] && [[ "$1" = mint || "$1" = revoke ]] && [[ "$2" =~ ^[0-9a-f]{40}$ ]] || {
  echo "use: $0 mint|revoke <40-character commit on main>" >&2; exit 2;
}
kits=(secrets/recovery/openbao-unseal-init-*.sops.json)
[ "${#kits[@]}" = 1 ] && [ -f "${kits[0]}" ] || { echo "error: expected one unseal recovery kit" >&2; exit 1; }
export SOPS_AGE_KEY_CMD="sh -c 'age-plugin-yubikey --identity | grep -m1 AGE-PLUGIN'"
# Finish opening the kit before SSH can prompt for its own key.
echo "Step 1 of 2: open the unseal recovery kit. Enter the PIV PIN and touch the YubiKey when it flashes." >&2
key="$(sops --decrypt --extract '["unseal_keys_b64"][0]' "${kits[0]}")"
[ -n "$key" ] || { echo "error: the unseal kit gave no share" >&2; exit 1; }
echo "Step 2 of 2: sign in to the gateway. If SSH asks, enter the FIDO PIN and touch the key." >&2
printf '%s\n' "$key" |
  ssh -o StrictHostKeyChecking=yes -T "${OPENBAO_GATEWAY:-prod-forge-gateway}" sudo -n platform-openbao "drill-token-$1" "$2"
