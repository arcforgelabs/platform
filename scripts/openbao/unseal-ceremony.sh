#!/usr/bin/env bash
# Run on a staff workstation with one YubiKey plugged in, when the transit
# unseal box prod-forge-openbao-unseal has restarted:
#
#   scripts/openbao/unseal-ceremony.sh <40-character commit installed on the gateway>
#
# The gateway runs only a commit it has already installed, so the newest
# commit on main can be refused. Read the right one first (this sign-in needs
# its own YubiKey touch) and use the installed_floor value it prints:
#
#   ssh "${OPENBAO_GATEWAY:-prod-forge-gateway}" sudo -n platform-role-self status <any 40-character commit>
#
# Opens the unseal box's recovery kit with the YubiKey (PIN and touch), then
# sends only its one share to `sudo platform-openbao unseal-open <commit>` on
# prod-forge-gateway. The share never reaches the screen, a file or an argument.
# On a machine where prod-forge-gateway is another login, set OPENBAO_GATEWAY,
# for example OPENBAO_GATEWAY=gateway-samuel. In Git Bash on Windows, put
# Windows OpenSSH before Git's ssh on PATH.
set -euo pipefail
set +x # never trace: the unseal share passes through this shell
cd "$(dirname "$0")/../.."

[ "$#" = 1 ] && [[ "$1" =~ ^[0-9a-f]{40}$ ]] || { echo "use: $0 <40-character commit installed on the gateway>" >&2; exit 2; }
kits=(secrets/recovery/openbao-unseal-init-*.sops.json)
[ "${#kits[@]}" = 1 ] && [ -f "${kits[0]}" ] || { echo "error: expected one unseal box recovery kit in secrets/recovery/" >&2; exit 1; }
export SOPS_AGE_KEY_CMD="sh -c 'age-plugin-yubikey --identity | grep -m1 AGE-PLUGIN'"
# Decrypt first, then sign in. In a pipe both ask for the one YubiKey at the
# same time, and the PIN prompt was lost (24 Dec 2026). The share stays in this
# shell's memory and goes to ssh on stdin through printf, a builtin.
echo "Step 1 of 2: open the unseal recovery kit. Enter the PIV PIN and touch the YubiKey when it flashes." >&2
share="$(sops --decrypt --extract '["unseal_keys_b64"][0]' "${kits[0]}")" ||
  { echo "error: the unseal recovery kit did not open; nothing was sent" >&2; exit 1; }
[ -n "$share" ] || { echo "error: the unseal kit gave no share; nothing was sent" >&2; exit 1; }
echo "Step 2 of 2: sign in to the gateway. If SSH asks, enter the FIDO PIN and touch the key." >&2
printf '%s\n' "$share" |
  ssh -T "${OPENBAO_GATEWAY:-prod-forge-gateway}" sudo -n platform-openbao unseal-open "$1"
