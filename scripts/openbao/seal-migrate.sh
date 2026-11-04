#!/usr/bin/env bash
# Finish the main OpenBao's seal move from the static seal to the transit
# unseal box (platform#675). Runs on prod-forge-gateway:
#
#   sudo platform-openbao seal-migrate <commit on main>   (recovery key on stdin)
#
# Before: `platform-openbao playbook` with openbao_seal: migrate (inventory)
# took a snapshot and restarted OpenBao sealed, in migration mode.
# scripts/openbao/seal-migrate-ceremony.sh on a YubiKey workstation opens the
# main recovery kit and pipes the recovery key here. The key goes from stdin
# to the HTTP API; it is never in argv, a file or the output.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools bao jq curl tailscale
[ ! -t 0 ] || die "the recovery key comes on stdin, from scripts/openbao/seal-migrate-ceremony.sh"
BAO_ADDR="${BAO_ADDR:-$(bao_addr "$OPENBAO_HOST")}"
export BAO_ADDR

status="$(curl -sS --fail "$BAO_ADDR/v1/sys/seal-status")" || die "cannot read the seal status at $BAO_ADDR; nothing done"
if [ "$(jq -r .type <<<"$status")" = transit ] && [ "$(jq -r .sealed <<<"$status")" = false ]; then
  say "the main OpenBao already uses the transit seal; nothing done"; exit 0
fi
[ "$(jq -r .sealed <<<"$status")" = true ] && [ "$(jq -r '.migration // false' <<<"$status")" = true ] ||
  die "the main OpenBao is not sealed in migration mode (run the playbook with openbao_seal: migrate first); nothing done"

[ "$(head -n 1 | tr -d '\r\n' | unseal_from_stdin migrate)" = false ] ||
  die "still sealed after the recovery key: wrong key? OpenBao keeps the static seal; run the ceremony again"
wait_unsealed || die "the main OpenBao did not unseal after the migration"
type="$(curl -sS --fail "$BAO_ADDR/v1/sys/seal-status" | jq -r .type)"
[ "$type" = transit ] || die "the main OpenBao unsealed but its seal type is $type, not transit"
say "the main OpenBao is unsealed and uses the transit seal; set openbao_seal: transit and run the playbook"
