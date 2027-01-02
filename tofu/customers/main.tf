# customers: one customer OpenClaw Gateway for each box in
# customers/<client id>.yaml. A version 1 file is one box; a
# version 2 file lists its boxes (customers/README.md). Adding a file or a box
# adds a Gateway; this file never changes for a new customer. The reference build is prod-golden, made by hand on
# 18 October 2026 (New Customer Gateway page, Test build tab).

locals {
  files = fileset(var.customers_dir, "*.yaml")

  customers = {
    for f in local.files :
    trimsuffix(f, ".yaml") => yamldecode(file("${var.customers_dir}/${f}"))
  }

  # One entry per box, keyed by the box ID. A version 1 file (no boxes) is
  # one box that keeps the client ID, so its addresses do not move. A box
  # takes the file's fields, then its own: agent_name, instance,
  # backup_prefix and support_access are per box.
  inventory = {
    for k, c in local.customers : k => {
      for b, box in try(c.boxes, { (k) = {} }) :
      b => merge({ for f, v in c : f => v if !contains(["boxes", "removed"], f) }, box, { account = k })
    }
  }
  # Only the reviewed pilot checkout overrides this map. The files remain
  # the sole source of shared support group members.
  pilot         = {}
  boxes_by_file = merge(local.inventory, local.pilot)
  boxes         = merge(values(local.boxes_by_file)...)

  pilot_valid = alltrue(flatten([
    for account, slots in local.pilot : [
      for slot, box in slots : try(
        !contains(keys(local.customers), account) &&
        alltrue([for k, c in local.customers :
          !contains(keys(local.inventory[k]), slot) &&
          !contains(keys(try(c.removed, {})), slot)
        ]) &&
        terraform.workspace == "box-${slot}" &&
        var.customers_dir == "../../customers" &&
        var.runner_canary_access.account == account &&
        var.runner_canary_access.slot == slot &&
        var.runner_canary_access.grant == box.grant,
        false
      )
    ]
  ]))

  # One state for each box (customers README, One state for each box). The
  # OpenTofu workspace names the state. "default" is the shared state: the
  # support group, the build token and the boxes that var.shared_state_boxes
  # names. "box-<box id>" is the own state of that one box, and of nothing
  # else. So two boxes build at the same time, and an apply can change only
  # the box of its own state.
  shared      = terraform.workspace == "default"
  own_box     = local.shared ? null : trimprefix(terraform.workspace, "box-")
  state_boxes = { for k, b in local.boxes : k => b if local.shared ? contains(var.shared_state_boxes, k) : k == local.own_box }

  # The order runner writes build for a box that is not standard (the
  # catalogue gives it; a person never chooses it). A team server is one bare
  # metal host with the same edge. Any other value goes to
  # module.gateway, which refuses it.
  # A team cloud box (plan Team) is one Vultr cloud instance with a block
  # volume for worktrees, with the same edge.
  team_boxes     = { for k, b in local.state_boxes : k => b if try(b.build, "standard") == "team-server" }
  cloud_boxes    = { for k, b in local.state_boxes : k => b if try(b.build, "standard") == "team-cloud" }
  standard_boxes = { for k, b in local.state_boxes : k => b if !contains(concat(keys(local.team_boxes), keys(local.cloud_boxes)), k) }

  rehearsal_ssh_email = local.own_box == "b2ka0z" && try(
    local.cloud_boxes["b2ka0z"].account == "c235hc" &&
    local.cloud_boxes["b2ka0z"].login == "arcforge" &&
    try(local.cloud_boxes["b2ka0z"].instance, "01") == "01", false
  ) ? var.samuel_email : null

  # Retirement must not remove Samuel from the existing shared group.
  # Normal plans keep the customer-derived policy; this adds no new member.
  support_emails = sort(distinct(concat(
    [for c in local.customers : c.support_email],
    var.c0test_retirement ? ["samuel@arcforge.au"] : [],
  )))

  # A grant opens access only when it names its end, who granted it and where
  # their written OK is recorded. The support_grants check
  # below reports a bad grant; this keeps it closed meanwhile.
  grant_ok = {
    for k, c in local.boxes : k => try(
      can(regex("^[0-9]{4}-[0-9]{2}-[0-9]{2}($|T00:00:00Z$)", tostring(c.support_access.until))) &&
      trimspace(try(c.support_access.granted_by, "")) != "" &&
      can(regex("^#[0-9]+$", try(c.support_access.record, ""))),
      false
    )
  }
}

data "cloudflare_zone" "space" {
  filter = {
    name = var.zone_name
  }

  # Every plan reads the zone, so a state with a wrong name stops here,
  # before any change.
  lifecycle {
    precondition {
      condition     = local.pilot_valid
      error_message = "The pilot needs a new account and slot and the exact reviewed workspace and Staff request."
    }
    precondition {
      condition     = local.shared || can(regex("^box-[bc][0-9a-hjkmnp-tv-z]{5}$", terraform.workspace))
      error_message = "The workspace is default (the shared state) or box-<box id> (the own state of one box)."
    }
    precondition {
      condition = alltrue([
        for box in local.support_ssh_boxes : try(box != "b2ka0z" && local.boxes[box].login == "arcforge", false)
      ])
      error_message = "SSH support pilot boxes must exist and use Arc Forge sign-in. Keep b2ka0z on named access."
    }
    precondition {
      condition     = local.shared || !contains(var.shared_state_boxes, coalesce(local.own_box, "-"))
      error_message = "This box is in the shared state (shared_state_boxes). It has no own state."
    }
    precondition {
      condition     = !local.shared || alltrue([for b in values(local.state_boxes) : try(b.archive, null) == null])
      error_message = "An archived team server must have its own state."
    }
    precondition {
      condition = var.runner_canary_access == null ? true : try(
        can(regex("^b[0-9a-hjkmnp-tv-z]{5}$", var.runner_canary_access.slot)) &&
        local.own_box == var.runner_canary_access.slot &&
        local.standard_boxes[var.runner_canary_access.slot].account == var.runner_canary_access.account &&
        try(local.standard_boxes[var.runner_canary_access.slot].build, "standard") == "standard",
        false
      )
      error_message = "Canary SSH access requires the exact reviewed Standard box and its account workspace."
    }
  }
}

# The login methods that exist in the Zero Trust organisation. email_code is
# Cloudflare's one-time PIN, made once for the whole organisation.
data "cloudflare_zero_trust_access_identity_providers" "all" {
  account_id = var.account_id
}

locals {
  idp_by_login = {
    email_code = one([for p in data.cloudflare_zero_trust_access_identity_providers.all.result : p.id if p.type == "onetimepin"])
    # Made by tofu/keycloak. Null until that stack is applied.
    arcforge = one([for p in data.cloudflare_zero_trust_access_identity_providers.all.result : p.id if p.type == "oidc" && p.name == "Arc Forge sign-in"])
  }
}

locals {
  # Not "Arc Forge support": a hand-built group outside any stack holds that
  # name, and Cloudflare group names are unique (Deploy #615).
  support_group_name = "Arc Forge support (customers)"
  build_token_name   = "Arc Forge gateway build (customers)"
}

# Shared by every Gateway: only Arc Forge support addresses. The shared state
# holds it; the own state of a box reads its ID (data.*.shared below).
resource "cloudflare_zero_trust_access_group" "support" {
  count = local.shared ? 1 : 0

  account_id = var.account_id
  name       = local.support_group_name
  include    = [for e in local.support_emails : { email = { email = e } }]

  lifecycle {
    precondition {
      condition     = length(local.support_emails) > 0
      error_message = "No customer file names a support_email."
    }
  }
}

# One token for the gateway's build runs to every customer host's sshd,
# through each host's tunnel. Only the gateway holds its
# secret: platform-customer-gateway reads it from the sensitive output below.
# Register row: docs/secrets/register.toml (customers-build-service-token).
resource "cloudflare_zero_trust_access_service_token" "build" {
  count = local.shared ? 1 : 0

  account_id = var.account_id
  name       = local.build_token_name
  duration   = "2160h"
}

# The two shared resources kept their one address before each box had its own
# state.
moved {
  from = cloudflare_zero_trust_access_group.support
  to   = cloudflare_zero_trust_access_group.support[0]
}

moved {
  from = cloudflare_zero_trust_access_service_token.build
  to   = cloudflare_zero_trust_access_service_token.build[0]
}

# The own state of a box makes neither shared resource. It reads their IDs
# from Cloudflare by name: an ID only, never the token's secret. Both must
# exist, so the shared state is applied before the first box.
data "cloudflare_zero_trust_access_groups" "shared" {
  count = local.shared ? 0 : 1

  account_id = var.account_id
  name       = local.support_group_name

  lifecycle {
    postcondition {
      condition     = length([for g in self.result : g.id if g.name == local.support_group_name]) == 1
      error_message = "The customers support group is missing or ambiguous."
    }
  }
}

data "cloudflare_zero_trust_access_service_tokens" "shared" {
  count = local.shared || var.runner_canary_access != null ? 0 : 1

  account_id = var.account_id
  name       = local.build_token_name

  lifecycle {
    postcondition {
      condition     = length([for t in self.result : t.id if t.name == local.build_token_name]) == 1
      error_message = "The customers build token is missing or ambiguous. Apply the shared state first (the default workspace)."
    }
  }
}

locals {
  support_group_id = local.shared ? cloudflare_zero_trust_access_group.support[0].id : one([
    for g in data.cloudflare_zero_trust_access_groups.shared[0].result : g.id if g.name == local.support_group_name
  ])
  build_token_id = var.runner_canary_access != null ? "" : local.shared ? cloudflare_zero_trust_access_service_token.build[0].id : one([
    for t in data.cloudflare_zero_trust_access_service_tokens.shared[0].result : t.id if t.name == local.build_token_name
  ])
}

module "gateway" {
  source   = "../modules/customer-gateway"
  for_each = local.standard_boxes

  client_id          = each.value.account
  box_id             = each.key == each.value.account ? null : each.key
  instance           = try(each.value.instance, "01")
  login              = each.value.login
  staff_email_domain = try(each.value.staff.email_domain, "")
  staff_emails       = try(each.value.staff.emails, [])
  agent_name         = each.value.agent_name
  build              = try(each.value.build, "standard")
  # A phone block (docs/plans/customer-phone-numbers.md) adds the voice host.
  voice = try(each.value.phone, null) != null
  # Every box has the <box id>-hooks host (no route to the box by itself).
  # hubspot: true routes /hubspot/webhook on it to the Gateway. hooks_host:
  # false only keeps a box built before the host as it is until its rollout.
  hubspot    = try(each.value.hubspot, false) == true
  hooks_host = try(each.value.hooks_host, true) != false

  ssh_group_support      = contains(local.support_ssh_boxes, each.key)
  ssh_support_group      = contains(local.support_ssh_boxes, each.key) && local.support_ssh_enabled ? { id = local.support_ssh_group_id } : null
  support_group_id       = local.support_group_id
  account_id             = var.account_id
  zone_id                = data.cloudflare_zone.space.zone_id
  zone_name              = var.zone_name
  team_name              = var.team_name
  identity_provider_id   = local.idp_by_login[each.value.login]
  gateway_ssh_public_key = var.gateway_ssh_public_key
  build_service_token_id = local.build_token_id
  runner_canary_access   = var.runner_canary_access != null
  # The customer grants support access through the end of the until day,
  # UTC. yamldecode turns an unquoted date into an RFC 3339
  # time; keep the day, and end at 00:00 UTC on the next one.
  support_until = local.grant_ok[each.key] ? timeadd("${substr(tostring(each.value.support_access.until), 0, 10)}T00:00:00Z", "24h") : null
}

# A team server: the same inputs and names, one bare metal host in place of
# the Linode. Keep this call in step with module.gateway above.
module "team_server" {
  source   = "../modules/team-server"
  for_each = local.team_boxes

  archived = try(each.value.archive, null) != null

  client_id          = each.value.account
  box_id             = each.key == each.value.account ? null : each.key
  instance           = try(each.value.instance, "01")
  login              = each.value.login
  staff_email_domain = try(each.value.staff.email_domain, "")
  staff_emails       = try(each.value.staff.emails, [])
  agent_name         = each.value.agent_name
  hubspot            = try(each.value.hubspot, false) == true
  hooks_host         = try(each.value.hooks_host, true) != false

  ssh_group_support      = contains(local.support_ssh_boxes, each.key)
  ssh_support_group      = contains(local.support_ssh_boxes, each.key) && local.support_ssh_enabled ? { id = local.support_ssh_group_id } : null
  support_group_id       = local.support_group_id
  account_id             = var.account_id
  zone_id                = data.cloudflare_zone.space.zone_id
  zone_name              = var.zone_name
  team_name              = var.team_name
  identity_provider_id   = local.idp_by_login[each.value.login]
  gateway_ssh_public_key = var.gateway_ssh_public_key
  build_service_token_id = local.build_token_id
  support_until          = local.grant_ok[each.key] ? timeadd("${substr(tostring(each.value.support_access.until), 0, 10)}T00:00:00Z", "24h") : null
}

# A team cloud box: the same inputs and names, one Vultr cloud instance and
# its worktree volume. Keep this call in step with module.team_server above.
module "team_cloud" {
  source   = "../modules/team-cloud"
  for_each = local.cloud_boxes

  direct_admin_boot = try(var.direct_admin_boot.host, "") == "prod-gw-${each.key}-${try(each.value.instance, "01")}" ? {
    ca    = var.direct_admin_boot.ca
    email = each.value.support_email
  } : null

  reef_service_tunnel = each.key == "cw42km" ? cloudflare_zero_trust_tunnel_cloudflared.reef_move[each.key].id : null
  reef_detach_only    = each.key == "cw42km" && var.reef_detach_only

  client_id          = each.value.account
  box_id             = each.key == each.value.account ? null : each.key
  instance           = try(each.value.instance, "01")
  login              = each.value.login
  staff_email_domain = try(each.value.staff.email_domain, "")
  staff_emails       = try(each.value.staff.emails, [])
  agent_name         = each.value.agent_name
  hubspot            = try(each.value.hubspot, false) == true
  hooks_host         = try(each.value.hooks_host, true) != false
  # A bigger size (platform#814): the order runner writes plan only when it
  # is not the module default. No line is the default (null, nullable).
  plan = try(each.value.plan, null)
  # The Haven replacement has a larger worktree volume (platform#2005).
  worktrees_gb      = each.key == "b2ka0z" ? 100 : 40
  ssh_named_support = each.key == "b2ka0z"
  ssh_support_email = each.key == "b2ka0z" ? local.rehearsal_ssh_email : null

  ssh_group_support      = contains(local.support_ssh_boxes, each.key)
  ssh_support_group      = contains(local.support_ssh_boxes, each.key) && local.support_ssh_enabled ? { id = local.support_ssh_group_id } : null
  support_group_id       = local.support_group_id
  account_id             = var.account_id
  zone_id                = data.cloudflare_zone.space.zone_id
  zone_name              = var.zone_name
  team_name              = var.team_name
  identity_provider_id   = local.idp_by_login[each.value.login]
  gateway_ssh_public_key = var.gateway_ssh_public_key
  build_service_token_id = local.build_token_id
  support_until          = local.grant_ok[each.key] ? timeadd("${substr(tostring(each.value.support_access.until), 0, 10)}T00:00:00Z", "24h") : null
}

# The file name is the client ID, so they can never disagree. The display
# name is the only place the client's real name is written.
# A grant names who made it and where it is recorded.
check "support_grants" {
  assert {
    condition     = alltrue([for k, c in local.boxes : try(c.support_access, null) == null || local.grant_ok[k]])
    error_message = "support_access needs until (YYYY-MM-DD), granted_by and record (#<issue>)."
  }
}

check "file_names" {
  assert {
    condition     = alltrue([for k, c in local.customers : try(c.id, k) == k])
    error_message = "A customer file's id field differs from its file name."
  }
  # An arcforge account keeps its name in its Keycloak Organization, so its
  # file may leave display_name out. A name that is set is unique.
  assert {
    condition = alltrue([for c in local.customers : try(c.login, "") == "arcforge" || trimspace(try(c.display_name, "")) != ""]) && length(distinct([
      for c in local.customers : lower(trimspace(c.display_name)) if trimspace(try(c.display_name, "")) != ""
    ])) == length([for c in local.customers : 1 if trimspace(try(c.display_name, "")) != ""])
    error_message = "Each email_code customer file needs a display_name, and no two files share one."
  }
}

# Box IDs are made by scripts/customers/client-id new --box. Only the first
# box may keep the client ID, and no box ID is used twice in the folder.
check "box_ids" {
  assert {
    condition = alltrue(flatten([
      for k, bs in local.boxes_by_file : [
        for b in keys(bs) : b == k || can(regex("^b[0-9abcdefghjkmnpqrstvwxyz]{5}$", b))
      ]
    ]))
    error_message = "A box ID is the file's client ID or b and five characters. Make one with scripts/customers/client-id new --box."
  }
  assert {
    condition     = length(local.boxes) == sum(concat([0], [for bs in local.boxes_by_file : length(bs)]))
    error_message = "A box ID is used in two customer files."
  }
  assert {
    condition = alltrue([for c in local.customers : try(c.boxes, null) == null || (
      (try(length(c.boxes), 0) > 0 || try(length(c.removed), 0) > 0) && length(setintersection(keys(c), ["agent_name", "instance", "backup_prefix", "support_access", "build"])) == 0
    )])
    error_message = "A version 2 file lists at least one box, or only removed boxes (boxes: {}). agent_name, instance, backup_prefix, support_access and build go in each box, not at the top."
  }
  # A box an Owner deleted (platform#819) stays under removed as the record.
  # It is never also a box: this stack builds only boxes.
  assert {
    condition     = alltrue([for c in local.customers : length(setintersection(keys(try(c.boxes, {})), keys(try(c.removed, {})))) == 0])
    error_message = "A box is both in boxes and in removed."
  }
}
