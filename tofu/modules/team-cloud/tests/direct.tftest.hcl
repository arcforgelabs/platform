mock_provider "cloudflare" {}
mock_provider "vultr" {}
mock_provider "random" {
  mock_resource "random_bytes" {
    defaults = { base64 = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=" }
  }
}

override_module {
  target = module.edge
  outputs = {
    host_secrets       = { tunnel_token = "synthetic" }
    tunnel_id          = "11111111-2222-3333-4444-555555555555"
    ssh_ca_public_key  = "ssh-ed25519 AAAAA"
    support_ssh_expiry = "20990101000000"
    support_open       = true
    access_app_id      = "app"
    access_aud         = "aud"
    backup_bucket      = "example"
  }
}
variables {
  client_id              = "c00001"
  box_id                 = "b00001"
  login                  = "arcforge"
  agent_name             = "Test"
  support_group_id       = "support"
  account_id             = "00000000000000000000000000000000"
  zone_id                = "00000000000000000000000000000000"
  zone_name              = "example.org"
  team_name              = "example"
  identity_provider_id   = "idp"
  build_service_token_id = "build"
  gateway_ssh_public_key = "ssh-ed25519 AAAAA"
}

run "unchanged" {
  command = plan
  assert {
    condition     = length(yamldecode(vultr_instance.gateway.user_data).runcmd) == 1
    error_message = "Unselected hosts must retain the original boot."
  }
}
run "direct" {
  command = plan
  variables {
    direct_admin_boot = { ca = "ssh-ed25519 BBBBB", email = "operator@arcforge.au" }
  }
  assert {
    condition = yamldecode(vultr_instance.gateway.user_data).runcmd[1] == [
      "bash", "-c", file("direct/install.sh"), "direct", "boot", "prod-gw-b00001-01", "20990101000000", "operator", "ssh-ed25519 BBBBB"
    ]
    error_message = "The shared installer must run after normal first boot with the named grant."
  }
}
run "legacy_ca" {
  command = plan
  variables {
    direct_admin_boot = { ca = "ssh-ed25519 AAAAA", email = "operator@arcforge.au" }
  }
  expect_failures = [vultr_instance.gateway]
}
