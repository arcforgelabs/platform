# Collision-free companion to the existing flat groups contract. Do not
# silently change that public claim: existing customer clients may consume it.
# The maintained Gateway and console admission paths use explicit email, not
# flat group names. A future group grant must match the ENTIRE path, never a
# suffix, contains(), basename or display name (e.g. /tenant-id/claw:opaque-id).
resource "keycloak_openid_client_scope" "group_paths" {
  realm_id               = keycloak_realm.arcforge.id
  name                   = "group_paths"
  description            = "Full group paths for namespace-safe authorization"
  include_in_token_scope = true
}

resource "keycloak_openid_group_membership_protocol_mapper" "group_paths" {
  realm_id            = keycloak_realm.arcforge.id
  client_scope_id     = keycloak_openid_client_scope.group_paths.id
  name                = "group_paths"
  claim_name          = "group_paths"
  full_path           = true
  add_to_id_token     = true
  add_to_access_token = true
  add_to_userinfo     = true
}
