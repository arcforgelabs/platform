# arc-a2a: one narrow door from Claude threads to Arc (platform#529).
#
#   Claude thread -> Claude cloud network proxy (adds both headers)
#     -> Access app "Arc A2A" on team.arcforge.au/a2a/v1 (service token only)
#     -> Haven Gateway, stock channels.a2a, peer "claude" (bearer token)
#
# Stock upstream only: OpenClaw's bundled A2A channel (docs/channels/a2a.md)
# and upstream's advice to give a machine client an Access service token
# (docs/gateway/cloudflare-access.md, step 4). Every other path on the host,
# the Agent Card included, stays behind the hand-built main app.
#
# Replaced by the customer file when Haven moves onto the platform (#127).

# The A2A peer bearer token. Arc checks it; it lives in this stack's
# encrypted state, so only reviewed code is planned with this stack's keys.
resource "random_password" "peer_token" {
  length  = 48
  special = false
}

# Machines only: the Claude cloud proxy sends this token's headers.
resource "cloudflare_zero_trust_access_service_token" "peer" {
  account_id = var.account_id
  name       = "Arc A2A peer ${var.peer}"
  duration   = "2160h"
}

resource "cloudflare_zero_trust_access_policy" "peer" {
  account_id = var.account_id
  name       = "Arc A2A: peer ${var.peer} service token only"
  decision   = "non_identity"
  include    = [{ service_token = { token_id = cloudflare_zero_trust_access_service_token.peer.id } }]
}

# A path app wins over the host's main app for this path only. The token
# opens /a2a/v1 and nothing else on the host.
resource "cloudflare_zero_trust_access_application" "a2a" {
  account_id = var.account_id
  type       = "self_hosted"
  name       = "Arc A2A"
  domain     = "${var.hostname}/a2a/v1"
  destinations = [{
    type = "public"
    uri  = "${var.hostname}/a2a/v1"
  }]

  app_launcher_visible = false
  session_duration     = "24h"

  policies = [
    { id = cloudflare_zero_trust_access_policy.peer.id, precedence = 1 },
  ]
}

# Xero sign-in for Haven's own Xero app (platform#1051). Xero's browser
# redirect has no Access session, so this one exact path is open. The Xero
# plugin's route (auth "plugin") accepts only a state that a pending
# `xero auth login` wrote on Haven, and the code is useless without that
# login's PKCE verifier. Every other path stays behind the main app.
resource "cloudflare_zero_trust_access_policy" "xero_callback" {
  account_id = var.account_id
  name       = "Haven Xero OAuth callback: bypass"
  decision   = "bypass"
  include    = [{ everyone = {} }]
}

resource "cloudflare_zero_trust_access_application" "xero_callback" {
  account_id = var.account_id
  type       = "self_hosted"
  name       = "Haven Xero OAuth callback"
  domain     = "${var.hostname}/xero/oauth/callback"
  destinations = [{
    type = "public"
    uri  = "${var.hostname}/xero/oauth/callback"
  }]

  app_launcher_visible = false

  policies = [
    { id = cloudflare_zero_trust_access_policy.xero_callback.id, precedence = 1 },
  ]
}
