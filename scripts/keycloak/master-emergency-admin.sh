# Fixed private master enrollment. The setup login has no admin role.
# shellcheck shell=bash

master_admin_write() {
  curl --fail --silent --show-error --connect-timeout 10 --max-time 30 \
    --request "$1" --header "@$run/header" --header 'Content-Type: application/json' \
    "${@:3}" "https://prod-keycloak.tail652898.ts.net/admin/realms/master${2:+/$2}" >/dev/null
}

master_admin_subject() {
  local group_id="$1"
  if [ "$group_id" = missing ]; then
    printf '%s\n' missing
    return
  fi
  admin_get "master/groups/$group_id/members?first=0&max=2" | jq -er '
    if type != "array" or length > 1 then error("ambiguous emergency account")
    elif length == 0 then "missing"
    else .[0] | if .username == .email and .enabled == true
      and (.email | test("^[^@]+@arcforge[.]au$"))
      and (.id | test("^[a-zA-Z0-9-]+$")) then .id
      else error("existing account does not match the emergency enrollment") end
    end'
}

master_admin_group() {
  local gid
  gid="$(admin_get 'master/groups?search=arcforge-emergency-admin-enrollment&exact=true' | jq -er '
    if length == 0 then "missing"
    elif length == 1 and .[0].path == "/arcforge-emergency-admin-enrollment"
      and (.[0].id | test("^[a-zA-Z0-9-]+$")) then .[0].id
    else error("ambiguous emergency enrollment group") end')"
  if [ "$gid" = missing ] && [ "${1:-}" = create ]; then
    printf '%s' '{"name":"arcforge-emergency-admin-enrollment"}' >"$run/emergency-group.json"
    master_admin_write POST groups --data-binary "@$run/emergency-group.json"
    gid="$(admin_get 'master/groups?search=arcforge-emergency-admin-enrollment&exact=true' |
      jq -er 'select(length == 1) | .[0] | select(.path == "/arcforge-emergency-admin-enrollment")
        | .id | select(test("^[a-zA-Z0-9-]+$"))')"
  fi
  if [ "$gid" != missing ]; then
    admin_get "master/groups/$gid/role-mappings" |
      jq -e 'type == "object" and ((.realmMappings // []) | length == 0)
      and ((.clientMappings // {}) | length == 0)' >/dev/null ||
      die "emergency enrollment group must have no roles"
  fi
  printf '%s\n' "$gid"
}

master_admin_check_identity() {
  local uid="$1" account_email="$2"
  admin_get "master/users/$uid" |
    jq -e --arg email "$account_email" '
      .username == $email and .email == $email and .enabled == true
      and (.federationLink // "") == "" and (.serviceAccountClientId // "") == ""
    ' >/dev/null || die "existing enrollment does not match the approved local account"
  admin_get "master/users/$uid/federated-identity" |
    jq -e 'type == "array" and length == 0' >/dev/null ||
    die "emergency account has a linked external identity"
}

master_admin_check_recovery() {
  admin_get master | jq -e '.realm == "master" and .resetPasswordAllowed == false' >/dev/null ||
    die "master password reset must be disabled for passkey-only emergency access"
  admin_get master/identity-provider/instances |
    jq -e 'type == "array" and all(.[]; .enabled == false)' >/dev/null ||
    die "master has an enabled external identity provider"
}

master_admin_enroll() {
  local uid="$1" account_email="$2" setup_password encoded_email group_id
  if [ "$uid" = missing ]; then
    encoded_email="$(printf '%s' "$account_email" | jq -Rs '@uri' -r)"
    admin_get "master/users?username=$encoded_email&exact=true" |
      jq -e 'type == "array" and length == 0' >/dev/null ||
      die "an existing account with that username is outside the enrollment group"
  else
    master_admin_check_identity "$uid" "$account_email"
  fi
  # Read directly from the attended terminal. Passwords stay out of argv,
  # logs and user creation representations.
  if [ "$uid" != missing ]; then
    admin_get "master/users/$uid/credentials" | jq -e 'type == "array" and length == 0' >/dev/null ||
      die "existing enrollment already has a credential; continue in the private console"
  fi
  IFS= read -r -s -p 'Choose a one-time enrollment password (20 or more characters): ' setup_password
  printf '\n' >&2
  [ "${#setup_password}" -ge 20 ] || die "enrollment password is too short"
  printf '%s' "$setup_password" |
    jq -Rs '{type:"password", value:., temporary:false}' >"$run/emergency-password.json"
  unset setup_password

  local origin=https://prod-keycloak.tail652898.ts.net
  admin_get master | jq -e --arg origin "$origin" '
    select(.realm == "master" and .attributes.frontendUrl == $origin and .browserFlow == "browser")
    | select((.webAuthnPolicyPasswordlessRpId // "") | . == "" or . == ($origin | sub("https://"; "")))
    | with_entries(select(.key | startswith("webAuthnPolicyPasswordless")
         or . == "oauth2DeviceCodeLifespan" or . == "oauth2DevicePollingInterval" or . == "attributes"))
    | if (.webAuthnPolicyPasswordlessRpEntityName // "") == ""
      then .webAuthnPolicyPasswordlessRpEntityName = "Arc Forge Keycloak" else . end
    | .webAuthnPolicyPasswordlessRpId = ($origin | sub("https://"; ""))
    | .webAuthnPolicyPasswordlessPasskeysEnabled = true
    | .webAuthnPolicyPasswordlessUserVerificationRequirement = "required"
    | .webAuthnPolicyPasswordlessResidentKey = "required"
    | .webAuthnPolicyPasswordlessAuthenticatorAttachment = "cross-platform"
    | .webAuthnPolicyPasswordlessAvoidSameAuthenticatorRegister = true
  ' >"$run/emergency-passkeys.json" ||
    die "master frontend, browser flow or passkey domain needs review"
  admin_get 'master/authentication/required-actions/webauthn-register-passwordless' |
    jq -e 'select(.alias == "webauthn-register-passwordless") | .enabled = true' >"$run/emergency-action.json"
  master_admin_write PUT '' --data-binary "@$run/emergency-passkeys.json"
  master_admin_write PUT authentication/required-actions/webauthn-register-passwordless \
    --data-binary "@$run/emergency-action.json"

  if [ "$uid" = missing ]; then
    group_id="$(master_admin_group create)"
    jq -n --arg email "$account_email" '{username:$email,email:$email,
      enabled:true,firstName:"Emergency",lastName:"Administrator",
      groups:["/arcforge-emergency-admin-enrollment"],
      requiredActions:["webauthn-register-passwordless"]}' >"$run/emergency-user.json"
    master_admin_write POST users --data-binary "@$run/emergency-user.json"
    uid="$(master_admin_subject "$group_id")"
    [ "$uid" != missing ] || die "emergency account creation could not be verified"
  fi
  admin_get "master/users/$uid/role-mappings/realm/composite" |
    jq -e 'type == "array" and all(.[]; .name != "admin")' >/dev/null ||
    die "setup account has admin rights; refusing a setup password"
  master_admin_write PUT "users/$uid/reset-password" --data-binary "@$run/emergency-password.json"
  say "Enroll your YubiKey at $origin/realms/master/account/ with the approved login."
  say "Admin role is pending enrollment verification."
}

master_admin_activate() {
  local uid="$1" password_id
  [ "$uid" != missing ] || die "emergency account has not been enrolled"
  admin_get "master/users/$uid/credentials" | jq -e '
    select(type == "array" and any(.[]; .type == "webauthn-passwordless"))
    | select(all(.[]; .type == "webauthn-passwordless" or .type == "password"))
    | [.[] | select(.type == "password") | .id]
    | select(length <= 1 and all(.[]; test("^[a-zA-Z0-9-]+$")))
  ' >"$run/emergency-password-id.json" || die "expected at least one passkey and no other credential types"
  password_id="$(jq -r '.[0] // empty' "$run/emergency-password-id.json")"
  if [ -n "$password_id" ]; then
    master_admin_write DELETE "users/$uid/credentials/$password_id"
  fi
  admin_get "master/users/$uid/credentials" |
    jq -e 'type == "array" and length > 0 and all(.[]; .type == "webauthn-passwordless")' >/dev/null ||
    die "passkey-only credentials could not be verified"
  # A session opened with the setup password must not carry the admin role.
  master_admin_write POST "users/$uid/logout"
  admin_get master/roles/admin |
    jq -e 'select(.name == "admin" and .clientRole == false) | [{id, name}]' >"$run/emergency-role.json"
  master_admin_write POST "users/$uid/role-mappings/realm" --data-binary "@$run/emergency-role.json"
  admin_get "master/users/$uid/role-mappings/realm" | jq -e 'any(.[]; .name == "admin")' >/dev/null
  say "Private emergency admin role verified. Test a fresh YubiKey sign-in now."
}

master_emergency_admin() {
  local uid group_id account_email
  [ -t 0 ] || die "emergency admin operations need the operator's attended terminal"
  IFS= read -r -s -p 'Approved Arc Forge email for this emergency account: ' account_email
  printf '\n' >&2
  [[ "$account_email" =~ ^[a-z0-9._+-]+@arcforge[.]au$ ]] ||
    die "expected a lowercase Arc Forge email address"
  bootstrap_env
  admin_session
  master_admin_check_recovery
  group_id="$(master_admin_group)"
  uid="$(master_admin_subject "$group_id")"
  case "$step" in
    master-admin-enroll) master_admin_enroll "$uid" "$account_email" ;;
    master-admin-activate)
      [ "$uid" != missing ] || die "emergency account has not been enrolled"
      master_admin_check_identity "$uid" "$account_email"
      master_admin_activate "$uid" ;;
  esac
}
