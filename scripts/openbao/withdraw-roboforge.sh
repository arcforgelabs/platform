#!/usr/bin/env bash
# Only the reviewed staff ceremony calls this fixed #1585 withdrawal.
# Do not revoke the shared auth mount, signing CA or other machines' credentials.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
need_tools bao jq openssl
[ "$#" = 1 ] && [ -n "${BAO_TOKEN:-}" ] || die "requires the staff ceremony"

machine=prod-gw-c235hc-01
policy=roboforge-machine
# Cut access before inspecting tokens and stored leaves. Try all four
# exact deletions even when one fails; never rotate either shared CA.
case "$1" in
  cutoff)
    failed=0
    bao delete "auth/cert/certs/$machine" >/dev/null || failed=1
    bao delete "pki-machines/roles/$machine" >/dev/null || failed=1
    bao delete "ssh-operators/roles/roboforge" >/dev/null || failed=1
    bao policy delete "$policy" >/dev/null || failed=1
    [ "$failed" = 0 ] || die "RoboForge cutoff incomplete; reconcile the four fixed grants"
    for path in "auth/cert/certs/$machine" "pki-machines/roles/$machine" ssh-operators/roles/roboforge; do
      response="" status=0
      response="$(bao read -format=json "$path" 2>&1)" || status=$?
      [ "$status" = 2 ] && [ "$response" = "No value found at $path" ] ||
        die "RoboForge cutoff unconfirmed for $path"
    done
    bao policy list -format=json | jq -e --arg name "$policy" 'type == "array" and index($name) == null' >/dev/null ||
      die "RoboForge ACL cutoff unconfirmed"
    say "RoboForge cert auth, issuer, signer and policy cut off"
    exit 0 ;;
  cleanup) ;;
  *) die "requires cutoff or cleanup" ;;
esac

accessors="$(bao list -format=json auth/token/accessors | jq -er 'if type == "array" then join("\n") else error("accessors") end')"
while IFS= read -r accessor; do
  [ -n "$accessor" ] || continue
  if ! info="$(printf '%s' "$accessor" | bao write -format=json auth/token/lookup-accessor accessor=- 2>&1)"; then
    grep -qE 'invalid accessor|bad token' <<<"$info" && continue
    die "cannot inspect token accessors; reconcile withdrawal"
  fi
  jq -e '.data.policies | type == "array"' <<<"$info" >/dev/null ||
    die "invalid token lookup; reconcile withdrawal"
  if jq -e --arg policy "$policy" '.data.policies | index($policy) != null' <<<"$info" >/dev/null; then
    jq -e --arg policy "$policy" --arg machine "$machine" '
      (.data.policies == [$policy] and ((.data.identity_policies // []) | length == 0))
      or (.data.meta.cert_name == $machine and .data.meta.common_name == $machine)
    ' <<<"$info" >/dev/null || die "mixed-policy RoboForge token needs staff provenance reconciliation"
    printf '%s' "$accessor" | bao write auth/token/revoke-accessor accessor=- >/dev/null 2>&1 ||
      die "machine token revocation failed; reconcile withdrawal"
  fi
done <<<"$accessors"

# The machine PKI stores leaves. Identify the exact CN using each public
# certificate before revoking; do not revoke by a loose name or serial prefix.
rc=0
certs="$(bao list -format=json pki-machines/certs 2>&1)" || rc=$?
if [ "$rc" = 2 ] && [ "$certs" = 'No value found at pki-machines/certs' ]; then
  certs='[]'
elif [ "$rc" != 0 ]; then
  die "cannot list machine certificates; reconcile withdrawal"
fi
serials="$(jq -er 'if type == "array" and all(.[]; test("^[0-9a-f]{2}(:[0-9a-f]{2})+$")) then join("\n") else error("serials") end' <<<"$certs")" ||
  die "invalid certificate list; reconcile withdrawal"
while IFS= read -r serial; do
  [ -n "$serial" ] || continue
  subject="$(bao read -field=certificate "pki-machines/cert/$serial" | openssl x509 -noout -subject -nameopt RFC2253)" ||
    die "cannot inspect a machine certificate; reconcile withdrawal"
  if [ "$subject" = "subject=CN=$machine" ]; then
    bao write pki-machines/revoke serial_number="$serial" >/dev/null ||
      die "leaf certificate revocation failed; reconcile withdrawal"
  fi
done <<<"$serials"
say "RoboForge token accessors and stored leaves withdrawn"
