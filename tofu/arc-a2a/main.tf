# Retirement keeps the legacy tokens and reusable policy objects in their own
# state while removing only the applications on the original Haven hostname.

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

removed {
  from = cloudflare_zero_trust_access_application.a2a

  lifecycle {
    destroy = true
  }
}

# Xero sign-in for Haven's own Xero app. Xero's browser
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

# The callback was absent from the live Access inventory. Remove the desired
# resource as well so a later apply cannot create it again.
removed {
  from = cloudflare_zero_trust_access_application.xero_callback

  lifecycle {
    destroy = true
  }
}
