#!/usr/bin/env bash
# Read-only: did the hourly Raft snapshot of an OpenBao host sign in and
# upload in the last 2 hours (platform#675, Deploy #739)?
#
#   sudo platform-openbao snapshot-check main|<commit on main>
#
# Runs on prod-forge-gateway. Reads the openbao-snapshot.service journal on
# the main host ($OPENBAO_HOST). The job prints names and sizes only, so the
# lines hold no key. Changes nothing and starts no job.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools ssh
journal="$(ssh "root@$OPENBAO_HOST" journalctl -u openbao-snapshot.service --since=-2h --no-pager -o cat)" ||
  die "cannot read the snapshot journal on $OPENBAO_HOST"
grep -E '^(login ok|uploaded )' <<<"$journal" || true
grep -q '^uploaded ' <<<"$journal" || die "no snapshot upload on $OPENBAO_HOST in the last 2 hours"
say "snapshot upload on $OPENBAO_HOST in the last 2 hours: ok"
