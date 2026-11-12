#!/usr/bin/env bash
# Read-only: did the hourly Raft snapshot of OpenBao sign in and upload in
# the last 2 hours (platform#675, Deploy #739)?
#
#   sudo platform-openbao snapshot-check main|<commit on main>
#
# Runs on prod-forge-gateway. Only the Raft leader uploads; a standby logs
# "standby: no snapshot upload" (platform#743). So it reads the
# openbao-snapshot.service journal on every production voter and passes when
# one of them uploaded. A voter it cannot reach is named, not fatal: the
# cluster check is raft-check. The job prints names and sizes only, so the
# lines hold no key. Changes nothing and starts no job.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools ssh
voters="${OPENBAO_SNAPSHOT_VOTERS:-$OPENBAO_HOST prod-forge-openbao-2 prod-forge-openbao-3}"
uploaded=""
for host in $voters; do
  if ! journal="$(ssh -o ConnectTimeout=10 "root@$host" journalctl -u openbao-snapshot.service --since=-2h --no-pager -o cat)"; then
    say "cannot read the snapshot journal on $host"
    continue
  fi
  grep -E '^(login ok|uploaded |standby)' <<<"$journal" | sed "s/^/$host: /" || true
  if grep -q '^uploaded ' <<<"$journal"; then uploaded="$uploaded $host"; fi
done
[ -n "$uploaded" ] || die "no snapshot upload on any voter ($voters) in the last 2 hours"
say "snapshot upload in the last 2 hours on:$uploaded: ok"
