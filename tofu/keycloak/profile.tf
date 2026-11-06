# Access and the Gateway use email, not sub. Keep its ownership at the
# realm administrator boundary: the public account console cannot claim an
# unused, pre-allowlisted address. VERIFY_EMAIL alone is not that boundary.
resource "keycloak_realm_user_profile" "arcforge" {
  realm_id                   = keycloak_realm.arcforge.id
  unmanaged_attribute_policy = "ADMIN_VIEW"

  attribute {
    name               = "username"
    required_for_roles = ["user"]
    permissions {
      view = ["admin", "user"]
      edit = ["admin"]
    }
    validator {
      name = "username-prohibited-characters"
    }
  }
  attribute {
    name               = "email"
    required_for_roles = ["user"]
    permissions {
      view = ["admin", "user"]
      edit = ["admin"]
    }
    validator {
      name = "email"
    }
    validator {
      name   = "length"
      config = { max = "255" }
    }
  }
  dynamic "attribute" {
    for_each = ["firstName", "lastName"]
    content {
      name = attribute.value
      permissions {
        view = ["admin", "user"]
        edit = ["admin", "user"]
      }
      validator {
        name   = "length"
        config = { max = "255" }
      }
      validator {
        name = "person-name-prohibited-characters"
      }
    }
  }
}
