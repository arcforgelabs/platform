#!/usr/bin/env bash
# Exercise the emergency admin after enrollment at the Keycloak API boundary.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
run="$(mktemp -d)"
trap 'rm -rf "$run"' EXIT
# shellcheck source-path=SCRIPTDIR source=master-emergency-admin.sh
. "$here/master-emergency-admin.sh"

die() { echo "$*" >&2; exit 1; }
say() { echo "$*"; }

admin_get() {
  case "$1" in
    'master/groups/group-1/members?first=0&max=2') cat "$run/subject.json" ;;
    'master/groups?search=arcforge-emergency-admin-enrollment&exact=true')
      echo '[{"id":"group-1","path":"/arcforge-emergency-admin-enrollment"}]' ;;
    master/groups/group-1/role-mappings) cat "$run/group-roles.json" ;;
    master/users/subject-1/credentials) cat "$run/credentials.json" ;;
    master) cat "$run/realm.json" ;;
    master/identity-provider/instances) cat "$run/providers.json" ;;
    master/users/subject-1) jq '.[0]' "$run/subject.json" ;;
    master/users/subject-1/federated-identity) cat "$run/federation.json" ;;
    master/roles/admin) echo '{"id":"admin-role","name":"admin","clientRole":false}' ;;
    master/users/subject-1/role-mappings/realm) echo '[{"name":"admin"}]' ;;
    *) die "unexpected GET $1" ;;
  esac
}
master_admin_write() {
  printf '%s %s\n' "$1" "$2" >>"$run/writes"
  case "$1 $2" in
    'DELETE users/subject-1/credentials/password-1')
      jq '[.[] | select(.type != "password")]' "$run/credentials.json" >"$run/remaining.json"
      mv "$run/remaining.json" "$run/credentials.json" ;;
    'POST users/subject-1/logout') ;;
    'POST users/subject-1/role-mappings/realm')
      jq -e '. == [{"id":"admin-role","name":"admin"}]' "${4#@}" >/dev/null ;;
    *) die "unexpected write $1 $2" ;;
  esac
}

[ "$(master_admin_subject missing)" = missing ]
echo '[]' >"$run/subject.json"
[ "$(master_admin_subject group-1)" = missing ]
jq -n --arg domain arcforge.au '
  ("synthetic-admin@" + $domain) as $email |
  [{id:"subject-1",username:$email,email:$email,enabled:true}]' >"$run/subject.json"
[ "$(master_admin_subject group-1)" = subject-1 ]
email="$(jq -r '.[0].email' "$run/subject.json")"
echo '[]' >"$run/federation.json"
master_admin_check_identity subject-1 "$email"
if (master_admin_check_identity subject-1 'different-login') >/dev/null 2>&1; then
  die "accepted an email different from the enrolled account"
fi
echo '[{"identityProvider":"unexpected"}]' >"$run/federation.json"
if (master_admin_check_identity subject-1 "$email") >/dev/null 2>&1; then
  die "accepted an externally linked account"
fi

echo '{"realm":"master","resetPasswordAllowed":false}' >"$run/realm.json"
echo '[]' >"$run/providers.json"
master_admin_check_recovery
echo '[{"enabled":true}]' >"$run/providers.json"
if (master_admin_check_recovery) >/dev/null 2>&1; then die "accepted an enabled identity provider"; fi
echo '[]' >"$run/providers.json"
echo '{"realm":"master","resetPasswordAllowed":true}' >"$run/realm.json"
if (master_admin_check_recovery) >/dev/null 2>&1; then die "accepted password reset"; fi

echo '{}' >"$run/group-roles.json"
[ "$(master_admin_group)" = group-1 ]
echo '{"realmMappings":[{"name":"unexpected-role"}]}' >"$run/group-roles.json"
if (master_admin_group) >/dev/null 2>&1; then die "accepted an enrollment group with a role"; fi

echo '[{"id":"password-1","type":"password"}]' >"$run/credentials.json"
if (master_admin_activate subject-1) >/dev/null 2>&1; then die "accepted an account with no passkey"; fi
[ ! -e "$run/writes" ]

echo '[{"id":"password-1","type":"password"},{"id":"key-1","type":"webauthn-passwordless"}]' >"$run/credentials.json"
master_admin_activate subject-1
jq -e '. == [{"id":"key-1","type":"webauthn-passwordless"}]' "$run/credentials.json" >/dev/null
diff -u <(printf '%s\n' 'DELETE users/subject-1/credentials/password-1' 'POST users/subject-1/logout' 'POST users/subject-1/role-mappings/realm') "$run/writes"

: >"$run/writes"
master_admin_activate subject-1
diff -u <(printf '%s\n' 'POST users/subject-1/logout' 'POST users/subject-1/role-mappings/realm') "$run/writes"
echo 'Emergency admin enrollment guards and activation order passed.'
