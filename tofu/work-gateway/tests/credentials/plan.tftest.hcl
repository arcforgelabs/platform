# Real Vultr provider configuration, with no refresh, state or provider API call.
# The only dependency is a synthetic Tailscale key. Cloudflare is not targeted.
mock_provider "tailscale" {
  mock_resource "tailscale_tailnet_key" {
    defaults = { key = "synthetic-one-time-join-key" }
  }
}

variables {
  state_passphrase           = "synthetic-state-passphrase-32-characters"
  gateway_ssh_public_key     = "ssh-ed25519 AAAATESTKEY gateway-test"
  widget_hostname            = "team-widgets.arcforge.space"
  staff_identity_provider_id = "synthetic-idp"
  staff                      = { emails = ["operator@arcforge.au"] }
  support_email              = "operator@arcforge.au"
}

run "vultr_provider_configuration" {
  command = plan
  plan_options {
    refresh = false
    target  = [vultr_bare_metal_server.work]
  }
  assert {
    condition     = vultr_bare_metal_server.work.plan == "vbm-6c-32gb-amd"
    error_message = "The real provider must configure for the approved bare-metal plan."
  }
}
