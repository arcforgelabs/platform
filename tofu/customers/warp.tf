# Connect a computer (Samuel, 25 Nov 2026: "WARP sign-in"). The OpenClaw
# desktop apps have no Cloudflare Access sign-in, and customer boxes are
# reachable only through Access (no tailnet). A computer enrolled in WARP with
# the person's own Arc Forge login passes Access as that person; each box's
# Allow policies still decide (tofu/modules/gateway-edge, allow_warp).
#
# One platform-wide change: after it, a customer connects a computer from the
# console alone (ui/src/features/onboarding/connect-computer.tsx), with no
# deploy per customer. Proved first with c0test (Deploy record). It lives
# with the box Access apps: the same key writes Access apps and policies.

# The account's Zero Trust organization is not managed here: its WARP sign-in
# stays off, and each box Access app opts in (allow_authenticate_via_warp
# overrides the organization setting). The provider writes the organization
# with a full PUT, so adopting it could reset fields this stack does not own.
# Cloudflare refuses allow_authenticate_via_warp on an app until the account's
# Client Authentication session duration is set: `1842 warp-session SHA`
# (platform-reviewed-apply warp-session) sets only that field, once.

# Who may enrol a computer: anyone who signs in with an Arc Forge login.
# Enrolment opens no box: the box's Access policies decide who gets in.
resource "cloudflare_zero_trust_access_policy" "warp_enrol" {
  # Account-wide: the shared state only, never the own state of a box.
  count = local.shared ? 1 : 0

  account_id       = var.account_id
  name             = "Connect a computer: enrol with an Arc Forge login"
  decision         = "allow"
  session_duration = "24h"
  include          = [{ login_method = { id = local.idp_by_login.arcforge } }]
}

resource "cloudflare_zero_trust_access_application" "warp_enrol" {
  # Account-wide: the shared state only, never the own state of a box.
  count = local.shared ? 1 : 0

  account_id                = var.account_id
  type                      = "warp"
  name                      = "Warp Login App"
  allowed_idps              = [local.idp_by_login.arcforge]
  auto_redirect_to_identity = true
  session_duration          = "24h"
  policies                  = [{ id = cloudflare_zero_trust_access_policy.warp_enrol[0].id, precedence = 1 }]
}

# Only Arc Forge traffic goes through WARP: the boxes, the sign-in host and
# the Access team domain (Cloudflare needs all three in Include mode). The
# rest of the computer's traffic does not touch Cloudflare.
# The default profile always exists; the provider edits it in place (PATCH).
resource "cloudflare_zero_trust_device_default_profile" "warp" {
  # Account-wide: the shared state only, never the own state of a box.
  count = local.shared ? 1 : 0

  account_id = var.account_id
  include = [
    { host = "*.arcforge.space", description = var.c0test_retirement ? "Agent boxes" : "Arc Forge gateway domains" },
    { host = "accounts.arcforge.au", description = var.c0test_retirement ? "Arc Forge sign-in (tofu/keycloak issuer_host)" : "Arc Forge sign-in" },
    { host = "${var.team_name}.cloudflareaccess.com", description = "Cloudflare Access team domain" },
  ]
  allowed_to_leave = true
  allow_updates    = true
}

# In Include mode the computer's DNS lookups still go to Cloudflare Gateway.
# We keep no record of a customer's lookups.
# Account-wide, written whole (PUT): all three rule types are set here.
resource "cloudflare_zero_trust_gateway_logging" "warp" {
  # Account-wide: the shared state only, never the own state of a box.
  count = local.shared ? 1 : 0

  account_id = var.account_id
  redact_pii = true
  settings_by_rule_type = {
    dns  = { log_all = false, log_blocks = false }
    http = { log_all = false, log_blocks = true }
    l4   = { log_all = false, log_blocks = true }
  }
}
