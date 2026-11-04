#!/usr/bin/env bash
# Put the transit unseal box prod-forge-openbao-unseal back to uninitialised
# after an unseal-init that stopped part way (platform#675). Runs on
# prod-forge-gateway:
#
#   sudo platform-openbao unseal-reset <commit on main>
#
# Only while nothing uses the box: it refuses when the main OpenBao's seal is
# transit, or when secrets/openbao/transit-token.sops.yaml is on main (the
# hand-over merged). It deletes nothing. It moves the box's Raft folder to
# /var/lib/openbao/raft.void-<UTC> and the gateway's recovery-kit copies of
# the unseal box to $RECOVERY_COPY_DIR/void/, so the old kit and data stay
# for a later, named delete. Then unseal-init can run again.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools bao jq curl tailscale ssh

[ ! -e "$REPO/secrets/openbao/transit-token.sops.yaml" ] ||
  die "secrets/openbao/transit-token.sops.yaml is on main: the hand-over merged; nothing done"
main_type="$(curl -sS --fail "$(bao_addr "$OPENBAO_HOST")/v1/sys/seal-status" | jq -r .type)" ||
  die "cannot read the main OpenBao's seal type; nothing done"
[ "$main_type" != transit ] || die "the main OpenBao uses the transit seal; nothing done"

BAO_ADDR="${BAO_ADDR:-$(bao_addr "$UNSEAL_HOST")}"
export BAO_ADDR
state="$(bao_state)"
[ "$state" != uninitialised ] || { say "the unseal box is already uninitialised; nothing done"; exit 0; }

ts="$(date -u +%Y%m%dT%H%M%SZ)"
# shellcheck disable=SC2029 # $ts is expanded here on purpose.
unseal_ssh "set -e
  systemctl stop openbao
  mv /var/lib/openbao/raft /var/lib/openbao/raft.void-$ts
  install -d -o openbao -g openbao -m 0700 /var/lib/openbao/raft
  systemctl start openbao"
say "Raft data moved to /var/lib/openbao/raft.void-$ts on $UNSEAL_HOST"

moved=0
for f in "$RECOVERY_COPY_DIR"/openbao-unseal-init-*.sops.json; do
  [ -e "$f" ] || continue
  install -d -m 0700 "$RECOVERY_COPY_DIR/void"
  mv "$f" "$RECOVERY_COPY_DIR/void/"
  moved=$((moved + 1))
done
say "$moved recovery-kit copy moved to $RECOVERY_COPY_DIR/void/"

for _ in $(seq 30); do
  # bao_state dies while OpenBao starts. Its exit ends only the command
  # substitution, so catch it here (4 Nov 2026: "|| true" inside the
  # substitution never ran, and set -e stopped the script on the first try).
  state="$(bao_state 2>/dev/null)" || state=""
  [ "$state" = uninitialised ] && { say "the unseal box is uninitialised; run unseal-init"; exit 0; }
  sleep 2
done
die "the unseal box did not come back uninitialised (state: ${state:-unreachable})"
