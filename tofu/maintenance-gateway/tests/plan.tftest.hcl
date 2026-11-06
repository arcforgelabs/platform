mock_provider "linode" {
  mock_resource "linode_firewall" {
    defaults = { id = "212351051" }
  }
}
mock_provider "tailscale" {}
variables {
  state_passphrase       = "synthetic-maintenance-passphrase-000000"
  linode_token           = "synthetic"
  gateway_ssh_public_key = "ssh-ed25519 AAAATEST gateway"
}
run "separate_internal_host" {
  command = plan
  assert {
    condition     = module.host.hostname == "prod-arc-maint-01"
    error_message = "The bootstrap stack must create the maintenance host, never Haven."
  }
}
