# Durable application-realm administration. No master admin, realm-admin,
# impersonation, realm creation or cross-realm grants. Bootstrap credentials
# are accepted only by the explicit migration step in platform-keycloak.
variable "management_auth_realm" {
  type    = string
  default = "arcforge"
  validation {
    condition     = contains(["master", "arcforge"], var.management_auth_realm)
    error_message = "Only the temporary master bootstrap or arcforge management realm is supported."
  }
}

variable "management_client_id" {
  type    = string
  default = "platform-management"
}

variable "management_client_secret" {
  type      = string
  sensitive = true
  default   = null
}

resource "keycloak_openid_client" "management" {
  realm_id                     = keycloak_realm.arcforge.id
  client_id                    = "platform-management"
  name                         = "Platform application realm management"
  access_type                  = "CONFIDENTIAL"
  service_accounts_enabled     = true
  standard_flow_enabled        = false
  implicit_flow_enabled        = false
  direct_access_grants_enabled = false
  # Service tokens contain only the roles assigned to this service account.
  full_scope_allowed    = true
  access_token_lifespan = 60
  lifecycle {
    prevent_destroy = true
  }
}

# Wait for the management client on first creation, not every realm update.
# Realm changes must not defer these lookups and replace role assignments.
data "keycloak_openid_client" "realm_management" {
  realm_id  = keycloak_openid_client.management.realm_id
  client_id = "realm-management"
}

# Realm configuration (flows, profile, events), client/scopes and users/groups
# are this stack's responsibility, and so are the Google and GitHub sign-in
# providers (manage-identity-providers, #1357). Do not grant realm-admin's
# extra powers.
locals {
  management_roles = toset(["manage-realm", "manage-clients", "manage-users", "manage-events", "manage-identity-providers"])
}

data "keycloak_role" "management" {
  for_each  = local.management_roles
  realm_id  = keycloak_openid_client.management.realm_id
  client_id = data.keycloak_openid_client.realm_management.id
  name      = each.value
}

resource "keycloak_openid_client_service_account_role" "management" {
  for_each                = local.management_roles
  realm_id                = keycloak_realm.arcforge.id
  service_account_user_id = keycloak_openid_client.management.service_account_user_id
  client_id               = data.keycloak_openid_client.realm_management.id
  role                    = data.keycloak_role.management[each.key].name
}
