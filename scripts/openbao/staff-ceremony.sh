#!/usr/bin/env bash
# Run on a staff workstation with one YubiKey plugged in (platform#220):
#
#   scripts/openbao/staff-ceremony.sh [--raft|--raft-rejoin|--revoke-stray-root] <main|40-character commit on main>
#
# --raft-rejoin runs the #1168 repair (raft-rejoin.sh): main joins the Raft
# cluster again at its tailnet name. --revoke-stray-root revokes every other
# root token, such as one a stopped run left valid (#1216).
#
# Opens the recovery kit with the YubiKey (PIN and touch) and pipes only the
# recovery key to `sudo platform-openbao staff <commit>` on prod-forge-gateway
# (staff-setup.sh). The key never reaches the screen, a file or an argument.
set -euo pipefail
cd "$(dirname "$0")/../.."

step=staff
case "${1:-}" in
  --raft) step=raft-staff; shift ;;
  --raft-rejoin) step=raft-rejoin-main; shift ;;
  --revoke-stray-root) step=revoke-stray-root; shift ;;
esac
[ "$#" = 1 ] && [[ "$1" = main || "$1" =~ ^[0-9a-f]{40}$ ]] || { echo "use: $0 [--raft|--raft-rejoin|--revoke-stray-root] <main|40-character commit on main>" >&2; exit 2; }
kits=(secrets/recovery/openbao-init-*.sops.json)
[ "${#kits[@]}" = 1 ] && [ -f "${kits[0]}" ] || { echo "error: expected one recovery kit in secrets/recovery/" >&2; exit 1; }
# age-plugin-yubikey gives the identity of the key that is plugged in.
export SOPS_AGE_KEY_CMD="sh -c 'age-plugin-yubikey --identity | grep -m1 AGE-PLUGIN'"
sops --decrypt --extract '["recovery_keys_b64"][0]' "${kits[0]}" |
  ssh -T "${OPENBAO_GATEWAY:-prod-forge-gateway}" sudo -n platform-openbao "$step" "$1"
