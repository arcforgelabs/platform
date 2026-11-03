#!/usr/bin/env bash
# Unseal the transit unseal box prod-forge-openbao-unseal after a restart
# (platform#675). Runs on prod-forge-gateway:
#
#   sudo platform-openbao unseal-open <commit on main>   (share on stdin)
#
# scripts/openbao/unseal-ceremony.sh on a YubiKey workstation opens the
# recovery kit and pipes the one share here. The share goes from stdin to the
# HTTP API; it is never in argv, a file or the output.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools bao jq curl tailscale
[ ! -t 0 ] || die "the share comes on stdin, from scripts/openbao/unseal-ceremony.sh"
BAO_ADDR="${BAO_ADDR:-$(bao_addr "$UNSEAL_HOST")}"
export BAO_ADDR
state="$(bao_state)"
case "$state" in
  unsealed) say "the unseal box is already unsealed; nothing done"; exit 0 ;;
  uninitialised) die "the unseal box is not initialised; run unseal-init" ;;
esac
[ "$(head -n 1 | tr -d '\r\n' | unseal_from_stdin)" = false ] || die "the unseal box is still sealed: wrong share?"
say "the unseal box is unsealed"
