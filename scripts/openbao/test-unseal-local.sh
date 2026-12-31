#!/usr/bin/env bash
# Core owns the loopback server exercise. Check the private journal reader.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
pass=0
ok() { pass=$((pass + 1)); say "ok: $*"; }

# unseal_snapshot_check reads the job's own lines. 4 Nov 2026: in
# journalctl's default format every line starts with a date and the unit, so
# '^uploaded ' never matched and unseal-init stopped after a good upload.
fake_journal="$work/journal"
unseal_ssh() {
  case "$*" in
    "systemctl start openbao-snapshot.service") return 0 ;;
    *"-o cat"*) cat "$fake_journal" ;;
    *) sed 's/^/Nov 04 08:48:59 box openbao-snapshot[1]: /' "$fake_journal" ;;
  esac
}
printf 'login ok\nuploaded arcforge-openbao-snapshots/box/x.snap (100 bytes)\n' >"$fake_journal"
(unseal_snapshot_check >/dev/null) || die "a good snapshot run failed the check"
printf 'login ok\ncurl: (22) The requested URL returned error: 403\n' >"$fake_journal"
if out="$(unseal_snapshot_check 2>&1)"; then die "a failed upload passed the check"; fi
grep -q 'returned error: 403' <<<"$out" || die "the check did not print the job's error"
ok "snapshot check passes a good upload, and stops on a failed one with the job's error"
say "passed: $pass"
