#!/usr/bin/env bash
# One fixed operation; the unseal share goes through stdin, never an argument.
set -euo pipefail
cd "$(dirname "$0")/../.."
[ "$#" = 2 ] && [[ "$1" = mint || "$1" = revoke ]] && [[ "$2" =~ ^[0-9a-f]{40}$ ]] || {
  echo "use: $0 mint|revoke <40-character commit on main>" >&2; exit 2;
}
kits=(secrets/recovery/openbao-unseal-init-*.sops.json)
[ "${#kits[@]}" = 1 ] && [ -f "${kits[0]}" ] || { echo "error: expected one unseal recovery kit" >&2; exit 1; }
export SOPS_AGE_KEY_CMD="sh -c 'age-plugin-yubikey --identity | grep -m1 AGE-PLUGIN'"
echo "Enter the YubiKey PIN. Then TOUCH THE KEY when it blinks. A missed touch can stop decryption." >&2
sops --decrypt --extract '["unseal_keys_b64"][0]' "${kits[0]}" |
  ssh -T "${OPENBAO_GATEWAY:-prod-forge-gateway}" sudo -n platform-openbao "drill-token-$1" "$2"
