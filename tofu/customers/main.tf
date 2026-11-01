# customers: one customer OpenClaw Gateway for each customers/<client id>.yaml
# (platform#117). Adding a file adds a Gateway; this file never changes for a
# new customer. The reference build is prod-golden, made by hand on
# 18 October 2026 (New Customer Gateway page, Test build tab).

locals {
  files = fileset(var.customers_dir, "*.yaml")

  customers = {
    for f in local.files :
    trimsuffix(f, ".yaml") => yamldecode(file("${var.customers_dir}/${f}"))
  }

  # Every customer's support address joins the one shared group.
  support_emails = sort(distinct([for c in local.customers : c.support_email]))
}

data "cloudflare_zone" "space" {
  filter = {
    name = var.zone_name
  }
}

# The login methods that exist in the Zero Trust organisation. email_code is
# Cloudflare's one-time PIN, made once for the whole organisation.
data "cloudflare_zero_trust_access_identity_providers" "all" {
  account_id = var.account_id
}

data "cloudflare_account_api_token_permission_groups_list" "r2_write" {
  account_id = var.account_id
  name       = "Workers R2 Storage Bucket Item Write"
}

locals {
  idp_by_login = {
    email_code = one([for p in data.cloudflare_zero_trust_access_identity_providers.all.result : p.id if p.type == "onetimepin"])
    # Made by tofu/keycloak. Null until that stack is applied.
    arcforge = one([for p in data.cloudflare_zero_trust_access_identity_providers.all.result : p.id if p.type == "oidc" && p.name == "Arc Forge sign-in"])
  }
}

# Shared by every Gateway: only Arc Forge support addresses.
resource "cloudflare_zero_trust_access_group" "support" {
  account_id = var.account_id
  name       = "Arc Forge support"
  include    = [for e in local.support_emails : { email = { email = e } }]

  lifecycle {
    precondition {
      condition     = length(local.support_emails) > 0
      error_message = "No customer file names a support_email."
    }
  }
}

module "gateway" {
  source   = "../modules/customer-gateway"
  for_each = local.customers

  client_id          = each.key
  instance           = try(each.value.instance, "01")
  login              = each.value.login
  staff_email_domain = try(each.value.staff.email_domain, "")
  staff_emails       = try(each.value.staff.emails, [])
  agent_name         = each.value.agent_name

  support_group_id             = cloudflare_zero_trust_access_group.support.id
  account_id                   = var.account_id
  zone_id                      = data.cloudflare_zone.space.zone_id
  zone_name                    = var.zone_name
  team_name                    = var.team_name
  identity_provider_id         = local.idp_by_login[each.value.login]
  r2_write_permission_group_id = one(data.cloudflare_account_api_token_permission_groups_list.r2_write.result).id
  operator_ssh_public_key      = var.operator_ssh_public_key
}

# The file name is the client ID, so they can never disagree. The display
# name is the only place the client's real name is written (platform#514).
check "file_names" {
  assert {
    condition     = alltrue([for k, c in local.customers : try(c.id, k) == k])
    error_message = "A customer file's id field differs from its file name."
  }
  assert {
    condition     = alltrue([for c in local.customers : trimspace(try(c.display_name, "")) != ""]) && length(distinct([for c in local.customers : lower(trimspace(try(c.display_name, "")))])) == length(local.customers)
    error_message = "Each customer file needs its own display_name."
  }
}
