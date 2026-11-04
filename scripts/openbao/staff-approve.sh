#!/usr/bin/env bash
# Approve waiting reads of vendor parent keys (platform#221, #244, #690). Run
# on workstation-01 when mint jobs on prod-forge-gateway print their accessors:
#
#   scripts/openbao/staff-approve.sh <accessor> [<accessor> ...]
#   scripts/openbao/staff-approve.sh --count <N>
#
# One sign-in with staff-login.py (your YubiKey; group staff-approve) approves
# the whole batch, at most 8 reads. With --count, sign in first, then start the
# mint jobs and paste each accessor they print, one per line: a slow sign-in
# then cannot use up the jobs' 5-minute windows.
#
# The script shows the path of each read. If any read is not a vendor parent
# key read, was approved already, or is listed twice, it approves none of
# them. One typed yes approves the listed reads only. It sees no value. Each
# mint job reads once and then revokes its wrapping token. The staff token is
# revoked on exit, and lives at most 15 minutes in any case.
#
# --expect <file> replaces the typed yes with Samuel's queue go (platform#696):
# the file is `scripts/gateway/queue-check reads` for the approved queue
# record, one path per line. The batch is approved only when the waiting
# paths are exactly those paths; else nothing is approved. The YubiKey
# sign-in is still his.
set -euo pipefail
cd "$(dirname "$0")/../.."
max=8
usage="usage: staff-approve.sh [--expect <file>] <accessor> [<accessor> ...] | staff-approve.sh [--expect <file>] --count <N> (N at most $max)"
fail() { echo "error: $*; nothing approved" >&2; exit 1; }
expect=""
if [ "${1:-}" = --expect ]; then
  [ -f "${2:-}" ] || { echo "$usage" >&2; exit 2; }
  expect="$2"
  shift 2
fi
if [ "${1:-}" = --count ]; then
  [ "$#" = 2 ] && [[ "$2" =~ ^[1-9]$ ]] || { echo "$usage" >&2; exit 2; }
  count="$2"
  set --
else
  count="$#"
fi
[ "$count" -ge 1 ] && [ "$count" -le "$max" ] || { echo "$usage" >&2; exit 2; }
is_accessor() { [[ "$1" =~ ^[A-Za-z0-9.]{8,64}$ ]]; }
for accessor in "$@"; do
  is_accessor "$accessor" || { echo "$usage" >&2; exit 2; }
done
[ -n "${BAO_ADDR:-}" ] || { echo "error: set BAO_ADDR" >&2; exit 1; }
for t in bao jq python3; do
  command -v "$t" >/dev/null || { echo "error: missing tool: $t" >&2; exit 1; }
done

python3 scripts/openbao/staff-login.py
trap 'bao token revoke -self >/dev/null 2>&1 || true' EXIT
accessors=("$@")
while [ "${#accessors[@]}" -lt "$count" ]; do
  read -r -p "Accessor $((${#accessors[@]} + 1)) of $count: " accessor || fail "input ended"
  is_accessor "$accessor" || fail "not an accessor: $accessor"
  accessors+=("$accessor")
done
[ "$(printf '%s\n' "${accessors[@]}" | sort -u | wc -l)" -eq "$count" ] || fail "an accessor is listed twice"

n=0
paths=()
for accessor in "${accessors[@]}"; do
  n=$((n + 1))
  request="$(bao write -format=json sys/control-group/request accessor="$accessor")" || fail "read $n is not waiting"
  path="$(jq -r .data.request_path <<<"$request")"
  paths+=("$path")
  echo "$n. $path"
  case "$path" in
    kv-admin/data/*) ;;
    *) fail "read $n is not a vendor parent key read" ;;
  esac
  [ "$(jq -r .data.approved <<<"$request")" = false ] || fail "read $n is approved already"
done
if [ -n "$expect" ]; then
  [ "$(printf '%s\n' "${paths[@]}" | sort)" = "$(grep -v '^$' "$expect" | sort)" ] \
    || fail "the waiting reads are not the reads on the approved queue record ($expect)"
  answer=yes
  echo "Approved by the queue go: the waiting reads are the reads on its record."
else
  read -r -p "Approve these $count reads? Type yes: " answer || answer=""
fi
[ "$answer" = yes ] || { echo "Not approved."; exit 1; }
n=0
for accessor in "${accessors[@]}"; do
  n=$((n + 1))
  bao write sys/control-group/authorize accessor="$accessor" >/dev/null
  echo "Approved $n of $count at $(date -u +%H:%M:%SZ)."
done
echo "Each mint job reads its key once, within 5 minutes of its request."
