# Customer accounts (platform#821; account model, 11 Nov 2026). An account is
# a Keycloak Organization: alias = client ID = account ID. Owners and Admins
# are the Organization's own groups /owners and /admins; a box's user list is
# /boxes/<box id>/operate and /boxes/<box id>/administer. The console Worker
# reads them live through the console-accounts client below. It never trusts
# a role in a token.

# The console Worker's machine key. Service account only: no browser sign-in,
# no password grant. Its secret goes to the Worker as a Worker secret (by
# OpenBao secret/keycloak-customer/console-accounts-client), never into the
# console bundle.
resource "keycloak_openid_client" "console_accounts" {
  realm_id  = keycloak_realm.arcforge.id
  client_id = "console-accounts"
  name      = "Platform console accounts"
  enabled   = true

  access_type                  = "CONFIDENTIAL"
  service_accounts_enabled     = true
  standard_flow_enabled        = false
  implicit_flow_enabled        = false
  direct_access_grants_enabled = false
  # Service tokens carry only the roles of this service account.
  full_scope_allowed    = true
  access_token_lifespan = 60
}

# manage-organizations: make an account, its groups and invites. It cannot
# read or change a person. Proved on Keycloak 26.8.1: alone it gets 403 on
# the members list, on group membership and on every /users call.
data "keycloak_role" "manage_organizations" {
  realm_id  = keycloak_realm.arcforge.id
  client_id = data.keycloak_openid_client.realm_management.id
  name      = "manage-organizations"
}

resource "keycloak_openid_client_service_account_role" "console_accounts" {
  realm_id                = keycloak_realm.arcforge.id
  service_account_user_id = keycloak_openid_client.console_accounts.service_account_user_id
  client_id               = data.keycloak_openid_client.realm_management.id
  role                    = data.keycloak_role.manage_organizations.name
}

# Keycloak's own fine-grained admin permissions (version 2, on with
# admin_permissions_enabled on the realm) give the rest, person by person
# and scope by scope, with no realm-wide manage-users. Keycloak makes the
# admin-permissions client when the switch is on.
data "keycloak_openid_client" "admin_permissions" {
  realm_id  = keycloak_realm.arcforge.id
  client_id = "admin-permissions"

  depends_on = [keycloak_realm.arcforge]
}

resource "keycloak_openid_client_client_policy" "console_accounts" {
  resource_server_id = data.keycloak_openid_client.admin_permissions.id
  realm_id           = keycloak_realm.arcforge.id
  name               = "console-accounts client"
  description        = "The Platform console Worker's machine key"
  logic              = "POSITIVE"
  decision_strategy  = "UNANIMOUS"
  clients            = [keycloak_openid_client.console_accounts.id]
}

# view: list an account's members and a person's accounts and groups.
# manage-group-membership: put a member in or out of the account's groups.
# Keycloak refuses a non-member in an Organization group (400), and a realm
# group still needs a Groups permission this client does not have (403).
# map-roles: give or take a realm role, but only a role that the Roles
# permission below also allows: the two sign-in rule roles.
# Not given: manage, reset-password, impersonate. So the key cannot change
# an email, a password or a second step (403 on Keycloak 26.8.1).
resource "keycloak_users_admin_permissions" "console_accounts" {
  realm_id          = keycloak_realm.arcforge.id
  name              = "console-accounts users"
  description       = "The console reads members, sets their account groups and their sign-in rule"
  scopes            = ["view", "manage-group-membership", "map-roles"]
  policies          = [keycloak_openid_client_client_policy.console_accounts.id]
  decision_strategy = "UNANIMOUS"
}

# The account sign-in rule (signin-rules.tf): the console gives each member
# the rule that their account Owner picked. map-role on these two roles only.
# Proved on Keycloak 26.8.1 with this permission and map-roles above: the
# key gives and takes both rule roles (204); any other realm role, a
# realm-management role, a role on its own service account and an email
# change get 403. role-mappings/realm/available lists only these two.
resource "keycloak_role_admin_permissions" "console_accounts_rules" {
  realm_id          = keycloak_realm.arcforge.id
  name              = "console-accounts sign-in rules"
  description       = "The console gives or takes the two sign-in rule roles, and no other role"
  role_ids          = [keycloak_role.second_step.id, keycloak_role.security_key.id]
  scopes            = ["map-role"]
  policies          = [keycloak_openid_client_client_policy.console_accounts.id]
  decision_strategy = "UNANIMOUS"
}

# uid: the Keycloak user ID, so the Worker finds the person without a search
# by email. A hint only: the Worker reads roles live.
resource "keycloak_openid_user_property_protocol_mapper" "access_uid" {
  realm_id            = keycloak_realm.arcforge.id
  client_id           = keycloak_openid_client.cloudflare_access.id
  name                = "uid"
  user_property       = "id"
  claim_name          = "uid"
  claim_value_type    = "String"
  add_to_id_token     = true
  add_to_access_token = true
  add_to_userinfo     = true
}
