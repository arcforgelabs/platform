#!/usr/bin/env bash
# Gate check 1 for platform#25: a snapshot restores on a throwaway host.
# It takes the newest snapshot under today's (else yesterday's) UTC prefix,
# refuses one older than 2 hours, and checks the file is a Raft snapshot
# before it restores anything.
#
#   sudo scripts/openbao/restore-drill.sh            # latest snapshot in R2
#   sudo scripts/openbao/restore-drill.sh --live     # a fresh snapshot instead
#
# Before: the isolated drill host uses the same transit key and its own token:
#   platform-openbao drill-host-up <commit>    (tofu workspace "drill")
#   platform-openbao drill-playbook <commit>   (inventory/drill.yml)
# and the read-only key openbao-r2-reader is in $R2_ENV, as mint-token wrote
# it (R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY).
# After: platform-openbao drill-host-down <commit>.
#
# The drill host is initialised with a throwaway init whose output is never
# kept: the restore replaces its keyring with production's, which the same
# transit key opens through the drill's separate token. The gateway then uses its
# production identity and reads the latest gate/ secret back.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools bao jq tailscale curl ssh
# This operation owns only tokens it obtains, never a caller token.
unset BAO_TOKEN
DRILL=prod-forge-openbao-drill
R2_ENV=/etc/arcforge/secrets/openbao/r2-reader.env
OPENBAO_SNAPSHOT_BUCKET=arcforge-openbao-snapshots

# A successful role run is not current target identity or seal evidence.
# Reject legacy production tags before source login, download or target init.
DRILL_ADDR="$(bao_addr "$DRILL")"
identity="$(ssh -i /root/.ssh/openbao-deploy -o IdentitiesOnly=yes -o BatchMode=yes \
  -o StrictHostKeyChecking=yes "root@$DRILL" tailscale status --json)" ||
  die "cannot verify drill identity; no snapshot fetched"
jq -e --arg host "$DRILL" --arg dns "${DRILL_ADDR#https://}" '
  .Self.HostName == $host and .Self.Tags == ["tag:openbao-drill"] and
  .Self.DNSName == ($dns | sub(":8200$"; "."))
' <<<"$identity" >/dev/null || die "unsafe drill identity; rebuild the admitted disposable target"
unset identity
status_rc=0
status="$(BAO_ADDR="$DRILL_ADDR" bao status -format=json)" || status_rc=$?
if { [ "$status_rc" != 0 ] && [ "$status_rc" != 2 ]; } ||
   ! jq -e '.type == "transit" and .initialized == false' <<<"$status" >/dev/null; then
  die "the drill must be a reachable fresh transit target; no snapshot fetched"
fi
unset status status_rc

work="$(mktemp -d /run/openbao-drill.XXXXXX)"
cleanup() {
  local rc=$?
  # Keep BAO_ADDR unchanged until its token is revoked or restore replaces it.
  if [ -n "${BAO_TOKEN:-}" ]; then
    if ! bao token revoke -self >/dev/null 2>&1; then
      say "token cleanup failed at $BAO_ADDR; reconcile the login token before another drill" >&2
      [ "$rc" != 0 ] || rc=1
    fi
    unset BAO_TOKEN
  fi
  rm -rf "$work"
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
READER="$work/r2-reader.curlrc"

# Newest snapshot key under one day's prefix (one day is at most 24 keys,
# far below ListObjectsV2's 1000-key page; a truncated page stops the drill).
newest_on() {
  local prefix="$OPENBAO_HOST/$1/" xml
  xml="$(curl -f -K "$READER" "$R2_ENDPOINT/$OPENBAO_SNAPSHOT_BUCKET?list-type=2&prefix=${prefix//\//%2F}")"
  if grep -q '<IsTruncated>true</IsTruncated>' <<<"$xml"; then die "listing of $prefix is truncated"; fi
  grep -o '<Key>[^<]*</Key>' <<<"$xml" | sed 's/<[^>]*>//g' | grep '\.snap$' | sort | tail -n 1 || true
}

# Seconds since the UTC stamp in a key such as host/2026/10/14/20261014T101500Z.snap.
snapshot_age() {
  local stamp
  stamp="$(basename "$1" .snap)"
  [[ "$stamp" =~ ^[0-9]{8}T[0-9]{6}Z$ ]] || die "cannot read a time from $1"
  echo $(($(date -u +%s) - $(date -u -d "${stamp:0:8} ${stamp:9:2}:${stamp:11:2}:${stamp:13:2}" +%s)))
}

if [ "${1:-}" = --live ]; then
  BAO_ADDR="$(bao_addr "$OPENBAO_HOST")"
  export BAO_ADDR
  BAO_TOKEN="$(gateway_login)"
  export BAO_TOKEN
  bao operator raft snapshot save "$work/raft.snap"
  bao token revoke -self >/dev/null
  unset BAO_TOKEN
  say "took a live snapshot from $OPENBAO_HOST"
else
  [ -f "$R2_ENV" ] || die "no R2 reader key at $R2_ENV: mint openbao-r2-reader (#219), or use --live"
  # shellcheck disable=SC1090
  . "$R2_ENV" # R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY
  R2_ENDPOINT="https://$R2_ACCOUNT_ID.r2.cloudflarestorage.com"
  # A curl config in the drill's memory folder, so the key is never in argv.
  printf 'user = "%s:%s"\naws-sigv4 = "aws:amz:auto:s3"\nsilent\nshow-error\nretry = 3\n' \
    "$R2_ACCESS_KEY_ID" "$R2_SECRET_ACCESS_KEY" >"$READER"
  unset R2_ACCESS_KEY_ID R2_SECRET_ACCESS_KEY
  latest="$(newest_on "$(date -u +%Y/%m/%d)")"
  [ -n "$latest" ] || latest="$(newest_on "$(date -u -d yesterday +%Y/%m/%d)")"
  [ -n "$latest" ] || die "no snapshot in R2 under $OPENBAO_HOST/ for today or yesterday (UTC)"
  snap_age="$(snapshot_age "$latest")"
  [ "$snap_age" -lt 7200 ] || die "newest snapshot $latest is $((snap_age / 60)) minutes old: the hourly job is failing"
  curl -f -K "$READER" -o "$work/raft.snap" "$R2_ENDPOINT/$OPENBAO_SNAPSHOT_BUCKET/$latest"
  say "fetched $latest ($(stat -c %s "$work/raft.snap") bytes, $((snap_age / 60)) minutes old)"
fi
check_snapshot "$work/raft.snap"
say "snapshot header ok"

BAO_ADDR="$DRILL_ADDR"
export BAO_ADDR
[ "$(bao_state)" = uninitialised ] || die "$DRILL is already initialised; rebuild it"

# Throwaway init: only its root token is used, in memory, for the restore.
BAO_TOKEN="$(bao operator init -recovery-shares=1 -recovery-threshold=1 -format=json | jq -r .root_token)"
export BAO_TOKEN
wait_unsealed || die "$DRILL did not unseal after the throwaway init"
bao operator raft snapshot restore -force "$work/raft.snap"
unset BAO_TOKEN
say "restored on $DRILL"

wait_unsealed || die "$DRILL is sealed after restore: check transit key, drill token and reachability"

BAO_TOKEN="$(gateway_login)" || die "gateway cannot sign in to the restored data"
export BAO_TOKEN
gate="$(bao kv list -mount=secret -format=json gate/ | jq -r '.[]' | sort | tail -n 1)"
[ -n "$gate" ] || die "no gate/ secret in the restored data; run gate-audit.sh on production first"
[ "$(bao kv get -mount=secret -field=result "gate/$gate")" = ok ] || die "gate/$gate did not read back"
bao token revoke -self >/dev/null
unset BAO_TOKEN
say "gate: snapshot restored on $DRILL; gateway signed in and read secret/gate/$gate"
say "next: platform-openbao drill-host-down <commit> deletes $DRILL"
