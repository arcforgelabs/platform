# Short names match the OpenBao policies. No staff group can read parent keys.
# arcforgelabs/platform#220; arcforgelabs/platform#215 step 4.2.
resource "keycloak_group" "openbao" {
  for_each = var.openbao_groups

  realm_id = keycloak_realm.staff.id
  name     = each.key
}

resource "keycloak_group_memberships" "openbao" {
  for_each = var.openbao_groups

  realm_id = keycloak_realm.staff.id
  group_id = keycloak_group.openbao[each.key].id
  members  = [for username in each.value : keycloak_user.staff[username].username]
}
