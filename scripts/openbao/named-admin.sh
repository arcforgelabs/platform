#!/usr/bin/env bash
# Create one named human administrator using the root token held by staff-setup.
# The password arrives on stdin, never in an argument, file or command output.
. "$(dirname "$0")/lib.sh"
set +x
need_tools bao jq curl
[ -n "${BAO_TOKEN:-}" ] || die "named admin needs the recovery ceremony"
[ "$BAO_ADDR" = https://prod-forge-openbao.tail652898.ts.net:8200 ] || die "wrong OpenBao endpoint"
[ ! -t 0 ] || die "password must arrive on the private input pipe"
IFS= read -r password || die "missing admin password"
[ "${#password}" -ge 32 ] && [ "${#password}" -le 128 ] || die "admin password must have 32 to 128 characters"
[ -z "$(cat)" ] || die "unexpected private input"

mounts="$(bao auth list -format=json)" || die "cannot inspect auth mounts"
jq -e 'type == "object" and (has("samuel-admin/") | not)' <<<"$mounts" >/dev/null ||
  die "named admin auth mount already exists; reconcile before another ceremony"
policies="$(bao policy list -format=json)" || die "cannot inspect policies"
jq -e 'type == "array" and (index("samuel-admin") == null)' <<<"$policies" >/dev/null ||
  die "named admin policy already exists; reconcile before another ceremony"

policy_new=false
mount_new=false
finished=false
on_exit() {
  local rc=$?
  if [ "$finished" != true ]; then
    if [ "$mount_new" = true ]; then
      bao auth disable samuel-admin >/dev/null 2>&1 ||
        say "WARNING: named admin auth mount removal unconfirmed" >&2
    fi
    if [ "$policy_new" = true ]; then
      bao policy delete samuel-admin >/dev/null 2>&1 ||
        say "WARNING: named admin policy removal unconfirmed" >&2
    fi
    say "named admin setup did not finish; reconcile before another attempt" >&2
  fi
  return "$rc"
}
trap on_exit EXIT
bao policy write samuel-admin "$REPO/scripts/openbao/policies/samuel-admin.hcl" >/dev/null ||
  die "named admin policy installation failed"
policy_new=true
bao auth enable -path=samuel-admin -listing-visibility=unauth userpass >/dev/null ||
  die "named admin auth mount installation failed"
mount_new=true
printf '%s' "$password" | jq -Rs '{password: ., policies: "samuel-admin", token_no_default_policy: true,
  token_ttl: "30m", token_max_ttl: "8h", token_explicit_max_ttl: "8h"}' |
  bao write auth/samuel-admin/users/samuel-admin - >/dev/null || die "named admin creation failed"

# The main endpoint can be a read-enabled standby. Wait for the user and
# later the login token there. Never replay a write or the password login.
wait_for_read() {
  local attempt result
  for attempt in {1..10}; do
    if result="$(BAO_CLIENT_TIMEOUT=2s BAO_MAX_RETRIES=0 bao "$@" 2>/dev/null)"; then
      printf '%s' "$result"
      return 0
    fi
    if [ "$attempt" -lt 10 ]; then sleep 0.5; fi
  done
  return 1
}
wait_for_read read -format=json auth/samuel-admin/users/samuel-admin |
  jq -e '.data | .token_policies == ["samuel-admin"] and .token_no_default_policy == true
    and .token_ttl == 1800 and .token_max_ttl == 28800 and .token_explicit_max_ttl == 28800' >/dev/null ||
  die "named admin settings not confirmed on main before login"
say "named admin settings verified on main before login"

# This login uses the new password without the root token. A successful write
# alone does not show that the account can administer the production cluster.
login="$(unset BAO_TOKEN; printf '%s' "$password" | jq -Rs '{password: .}' |
  curl -q -sS --fail-with-body --max-time 10 --noproxy '*' \
    -H 'Content-Type: application/json' --data-binary @- \
    "$BAO_ADDR/v1/auth/samuel-admin/login/samuel-admin")" ||
  die "named admin login failed"
unset password
admin_token="$(jq -er '.auth | select(.metadata.username == "samuel-admin") |
  .client_token | select(type == "string" and length > 0)' <<<"$login")" ||
  die "named admin login returned no token"
unset login
BAO_TOKEN="$admin_token" wait_for_read token lookup -format=json | jq -e '
  .data.policies == ["samuel-admin"]
' >/dev/null || die "named admin policy was not attached"
BAO_TOKEN="$admin_token" bao token capabilities -format=json sys/auth/samuel-admin |
  jq -e 'if type == "array" then index("sudo") != null
    elif type == "object" then (.capabilities | type == "array" and (index("sudo") != null))
    else false end' >/dev/null ||
  die "named admin lacks sudo capability"
BAO_TOKEN="$admin_token" bao token revoke -self >/dev/null || die "named admin test token revoke failed"
unset admin_token
finished=true
say "named admin login and privileged capability verified; test token revoked"
