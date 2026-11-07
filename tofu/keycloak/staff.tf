# Public application identities only. Private staff/master/Workspace subjects
# remain separate even when their email is the same. This is NOT an app grant.
variable "application_staff" {
  type = map(object({
    first_name = string
    last_name  = string
    enabled    = bool
  }))
  default     = {}
  description = "Reviewed public application staff roster, keyed by immutable email. Retain revoked entries with enabled=false; never rename/delete/recreate a subject. No passwords or emailVerified overrides."

  validation {
    condition = alltrue([for email, person in var.application_staff :
      can(regex("^[a-z0-9][a-z0-9._+-]*@arcforge[.]au$", email)) &&
      email != "identity@arcforge.au" && trimspace(person.first_name) != "" && trimspace(person.last_name) != ""
    ])
    error_message = "Use individual lowercase Arc Forge staff emails and names. identity@ is Tier-0, not an application account."
  }
}

resource "keycloak_user" "application_staff" {
  for_each = var.application_staff

  realm_id         = keycloak_realm.arcforge.id
  username         = each.key
  email            = each.key
  first_name       = each.value.first_name
  last_name        = each.value.last_name
  enabled          = each.value.enabled
  email_verified   = false
  required_actions = ["VERIFY_EMAIL", "CONFIGURE_TOTP", "UPDATE_PASSWORD"]

  lifecycle {
    # Changing a map key would destroy the old subject. Explicitly refuse it.
    prevent_destroy = true
    # Keycloak owns verification and completion, not subsequent tofu applies.
    ignore_changes = [email_verified, required_actions]
  }
  depends_on = [keycloak_realm_user_profile.arcforge]
}

output "application_staff_subjects" {
  description = "Non-secret public-realm subjects. Compare these immutable IDs during enrollment/revocation; not private staff or master IDs."
  value = { for email, user in keycloak_user.application_staff : email => {
    subject = user.id
    enabled = user.enabled
  } }
}
