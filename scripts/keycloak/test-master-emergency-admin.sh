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
    'master/users?username=identity%40arcforge.au&exact=true') cat "$run/subject.json" ;;
    master/users/subject-1/groups) cat "$run/groups.json" ;;
    master/users/subject-1/credentials) cat "$run/credentials.json" ;;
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

echo '[]' >"$run/subject.json"
[ "$(master_admin_subject)" = missing ]
echo '[{"id":"subject-1","username":"identity@arcforge.au","email":"identity@arcforge.au","enabled":true}]' >"$run/subject.json"
echo "[]" >"$run/groups.json"
if (master_admin_subject) >/dev/null 2>&1; then die "matched a pre-existing unmarked account"; fi

echo '[{"path":"/arcforge-emergency-admin-enrollment"}]' >"$run/groups.json"
[ "$(master_admin_subject)" = subject-1 ]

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
