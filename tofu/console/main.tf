# console: the customer console at console.arcforge.au (platform#170). The
# console code is public, in arcforgelabs/portal; this stack holds the parts
# that need our keys or customer data:
#
#   person -> Cloudflare Access (Arc Forge sign-in, tofu/zitadel)
#          -> Worker arcforge-console (checks Cf-Access-Jwt-Assertion)
#          -> KV CLAWS, key "claws": the claws each person may open
#
# The Worker filters claws per person, so the Access app lets in anyone who
# signed in through Arc Forge sign-in. Zitadel itself refuses anyone with no
# role on the project.

locals {
  files = fileset(var.customers_dir, "*.yaml")

  customers = {
    for f in local.files :
    trimsuffix(f, ".yaml") => yamldecode(file("${var.customers_dir}/${f}"))
  }

  # The console's claw list. Names and staff addresses only: no secret.
  claws = [
    for name, c in local.customers : {
      name          = name
      label         = try(c.agent_name, name)
      hostname      = "${name}.${var.claw_zone_name}"
      emails        = try(c.staff.emails, [])
      email_domains = try(c.staff.email_domain, "") == "" ? [] : [c.staff.email_domain]
      groups        = ["claw:${name}"]
    }
  ]
}

# Made by tofu/zitadel. The plan fails here until that stack is applied.
data "cloudflare_zero_trust_access_identity_providers" "all" {
  account_id = var.account_id
}

locals {
  sign_in = one([for p in data.cloudflare_zero_trust_access_identity_providers.all.result : p.id if p.type == "oidc" && p.name == "Arc Forge sign-in"])
}

resource "cloudflare_zero_trust_access_policy" "signed_in" {
  account_id       = var.account_id
  name             = "Customer console: signed in with Arc Forge sign-in"
  decision         = "allow"
  session_duration = "24h"
  include          = [{ login_method = { id = local.sign_in } }]

  lifecycle {
    precondition {
      condition     = local.sign_in != null
      error_message = "No Access login method named \"Arc Forge sign-in\": apply tofu/zitadel first."
    }
  }
}

# The app exists before the address does, so the console is never open.
resource "cloudflare_zero_trust_access_application" "console" {
  account_id = var.account_id
  type       = "self_hosted"
  name       = "Customer console"
  domain     = var.hostname
  destinations = [{
    type = "public"
    uri  = var.hostname
  }]

  allowed_idps              = [local.sign_in]
  auto_redirect_to_identity = true

  app_launcher_visible       = false
  http_only_cookie_attribute = true
  session_duration           = "24h"

  policies = [
    { id = cloudflare_zero_trust_access_policy.signed_in.id, precedence = 1 },
  ]
}

resource "cloudflare_workers_kv_namespace" "claws" {
  account_id = var.account_id
  title      = "arcforge-console-claws"
}

resource "cloudflare_workers_kv" "claws" {
  account_id   = var.account_id
  namespace_id = cloudflare_workers_kv_namespace.claws.id
  key_name     = "claws"
  value        = jsonencode(local.claws)
}

# The file name is the short name, so they can never disagree.
check "file_names" {
  assert {
    condition     = alltrue([for k, c in local.customers : try(c.name, k) == k])
    error_message = "A customer file's name field differs from its file name."
  }
}
