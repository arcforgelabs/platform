# Machine identities on the main Vultr account (organisation "Arc Forge
# Labs"), platform#199. Each is a Vultr service user: API only, no console
# sign-in, only the ACLs its job needs. Vultr returns the user's API key once,
# at create; it stays in this stack's encrypted state, and
# scripts/vultr/place-keys writes it into the job's env file on the gateway.
# Nobody sees or pastes it. README.md has the steps.

# Vultr wants a password even for a service user, which cannot sign in with
# it. It is random, kept only in the encrypted state, and never used.
resource "random_password" "user" {
  for_each = var.identities

  length      = 48
  min_upper   = 2
  min_lower   = 2
  min_numeric = 2
  special     = false
}

resource "vultr_user" "service" {
  for_each = var.identities

  name         = "svc-${each.key}"
  email        = "vultr-${each.key}@${var.email_domain}"
  password     = random_password.user[each.key].result
  service_user = true
  api_enabled  = true
  acl          = each.value.acl

  lifecycle {
    # Vultr does not return the password.
    ignore_changes = [password]
  }
}
