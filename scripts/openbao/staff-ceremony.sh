#!/usr/bin/env bash
# Run on a staff workstation with one YubiKey plugged in:
#
#   scripts/openbao/staff-ceremony.sh [--raft|--revoke-stray-root|--gateway-role-only|--runner-github-only|--admin-account] <main|40-character commit on main>
#
# --revoke-stray-root revokes every other root token, such as one a stopped
# run left valid (#1216). The #1168 repair is now raft-recover (no key).
#
# Opens the recovery kit with the YubiKey (PIN and touch), then pipes only the
# recovery key to `sudo platform-openbao staff <commit>` on prod-forge-gateway
# (staff-setup.sh). The key never reaches the screen, a file or an argument.
# Sign in as the samuel operator (all keys verify-required): on a machine
# where prod-forge-gateway is another login, set OPENBAO_GATEWAY, for example
# OPENBAO_GATEWAY=gateway-samuel.
set -euo pipefail
set +x # never trace: the recovery key passes through this shell
cd "$(dirname "$0")/../.."

step=staff
case "${1:-}" in
  --raft) step=raft-staff; shift ;;
  --gateway-role-only) step=gateway-role; shift ;;
  --runner-github-only) step=runner-github; shift ;;
  --revoke-stray-root) step=revoke-stray-root; shift ;;
  --admin-account) step=admin-account; shift ;;
esac
[ "$#" = 1 ] && [[ "$1" = main || "$1" =~ ^[0-9a-f]{40}$ ]] || { echo "use: $0 [--raft|--revoke-stray-root|--gateway-role-only|--runner-github-only|--admin-account] <main|40-character commit on main>" >&2; exit 2; }
if [ "$step" = admin-account ]; then
  [[ "$1" =~ ^[0-9a-f]{40}$ ]] || { echo "use the full reviewed commit for the named admin account" >&2; exit 2; }
  printf 'Create Samuel OpenBao admin for #2059\nSource %s\nUse a new password already saved in Bitwarden.\n' "$1" >&2
  IFS= read -r -s -p 'Password: ' password </dev/tty || exit 1
  printf '\n' >&2
  IFS= read -r -s -p 'Repeat password: ' confirmation </dev/tty || exit 1
  printf '\n' >&2
  [ "$password" = "$confirmation" ] && [ "${#password}" -ge 32 ] && [ "${#password}" -le 128 ] ||
    { echo 'Passwords differ or length is outside 32 to 128 characters; nothing sent.' >&2; exit 1; }
  unset confirmation
fi
if [ "$step" = runner-github ]; then
  [[ "$1" =~ ^[0-9a-f]{40}$ ]] || { echo "use the full reviewed commit for GitHub job JWT setup" >&2; exit 2; }
  printf 'Set up the GitHub job JWT mount\nOpenBao prod-forge-openbao\nSource %s\n' "$1" >&2
fi
if [ "$step" = gateway-role ]; then
  if [[ ! "$1" =~ ^[0-9a-f]{40}$ ]]; then
    echo "use the full reviewed commit for the gateway approval rule" >&2
    exit 2
  fi
  printf 'Restore the OpenBao gateway approval rule
Gateway prod-forge-gateway
OpenBao prod-forge-openbao
Source %s
' "$1" >&2
fi
kits=(secrets/recovery/openbao-init-*.sops.json)
[ "${#kits[@]}" = 1 ] && [ -f "${kits[0]}" ] || { echo "error: expected one recovery kit in secrets/recovery/" >&2; exit 1; }
# age-plugin-yubikey gives the identity of the key that is plugged in.
export SOPS_AGE_KEY_CMD="sh -c 'age-plugin-yubikey --identity | grep -m1 AGE-PLUGIN'"
# Decrypt first, then sign in. In a pipe both ask for a YubiKey PIN on the
# one terminal at the same time, and the gateway sign-in read the kit PIN
# (27 Nov 2026). The key stays in this shell's memory and goes to ssh on
# stdin through printf, a builtin, so it is never an argument or a file.
echo "Step 1 of 2: open the recovery kit. Type the YubiKey PIV PIN (prompt 'Enter PIN for YubiKey with serial'), then touch the key when it flashes, within about 15 seconds." >&2
key=$(sops --decrypt --extract '["recovery_keys_b64"][0]' "${kits[0]}")
[ -n "$key" ] || { echo "error: the recovery kit gave no key" >&2; exit 1; }
echo "Step 2 of 2: sign in to the gateway. Type the FIDO PIN (prompt 'Enter PIN for ED25519-SK key'), then touch the key." >&2
connection=(-T)
if [[ "$step" = gateway-role || "$step" = runner-github ]]; then
  connection+=(-o StrictHostKeyChecking=yes --)
  gateway=gateway-samuel
else
  gateway="${OPENBAO_GATEWAY:-prod-forge-gateway}"
fi
if [ "$step" = admin-account ]; then
  command -v powershell.exe >/dev/null && command -v cygpath >/dev/null ||
    { echo 'named admin ceremony needs the enrolled Windows gateway launcher' >&2; exit 1; }
  [ -f "$HOME/.ssh/gateway-ssh.ps1" ] ||
    { echo 'named admin ceremony needs the enrolled Windows gateway launcher' >&2; exit 1; }
  launcher="$(cygpath -w "$HOME/.ssh/gateway-ssh.ps1")"
  printf '%s\n%s\n' "$key" "$password" |
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$launcher" \
      -Purpose '#2059 OpenBao admin' -Data 'Recovery kit to main OpenBao' -NoTty \
      -RemoteCommand "sudo -n platform-openbao admin-account $1"
  unset password key
else
  printf '%s\n' "$key" |
    ssh "${connection[@]}" "$gateway" sudo -n platform-openbao "$step" "$1"
  unset key
fi
