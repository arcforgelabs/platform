mock_provider "linode" {
  mock_resource "linode_firewall" {
    defaults = { id = "1000001" }
  }
}
variables {
  state_passphrase     = "synthetic-state-passphrase-long-enough-000"
  linode_token         = "synthetic"
  tailscale_authkey    = "tskey-auth-synthetic"
  bootstrap_public_key = "ssh-ed25519 AAAASYNTHETIC test"
  source_commit        = "1111111111111111111111111111111111111111"
  deploy               = "Deploy2059"
  archive_sha256       = "2222222222222222222222222222222222222222222222222222222222222222"
}
run "independent_build" {
  command = plan
  assert {
    condition = (
      !yamldecode(base64decode(linode_instance.replacement.metadata[0].user_data)).ssh.emit_keys_to_console &&
      length(yamldecode(base64decode(linode_instance.replacement.metadata[0].user_data)).runcmd) == 2 &&
      strcontains(yamldecode(base64decode(linode_instance.replacement.metadata[0].user_data)).runcmd[0][3], "cat /etc/ssh/ssh_host_ed25519_key.pub > /dev/console") &&
      strcontains(yamldecode(base64decode(linode_instance.replacement.metadata[0].user_data)).runcmd[0][3], "ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub -E sha256 > /dev/console") &&
      strcontains(yamldecode(base64decode(linode_instance.replacement.metadata[0].user_data)).runcmd[0][3], "ARC FORGE REPLACEMENT ED25519 HOST KEY BEGIN")
    )
    error_message = "Emit only a marked public ed25519 key and SHA256 fingerprint on the replacement console."
  }
  assert {
    condition = (
      linode_instance.replacement.label == "prod-forge-gateway-next" &&
      linode_instance.replacement.region == "ap-southeast" &&
      linode_instance.replacement.type == "g6-standard-2" &&
      linode_instance.replacement.image == "linode/ubuntu26.04" &&
      !linode_instance.replacement.backups_enabled &&
      tostring(linode_instance.replacement.firewall_id) == "1000001"
    )
    error_message = "Only the named replacement, beside the live VPS."
  }
  assert {
    condition = (
      linode_firewall.replacement.inbound_policy == "DROP" &&
      linode_firewall.replacement.outbound_policy == "ACCEPT"
    )
    error_message = "Close public inbound from creation."
  }
  assert {
    condition = length([
      for f in yamldecode(base64decode(linode_instance.replacement.metadata[0].user_data)).write_files : f
      if f.path == "/etc/arcforge-first-install.json" && f.permissions == "0600" &&
      jsondecode(f.content).source == var.source_commit && jsondecode(f.content).archive_sha256 == var.archive_sha256 && jsondecode(f.content).deploy == var.deploy
    ]) == 1
    error_message = "Pin reviewed source and archive in root-only firstboot trust."
  }
  assert {
    condition = length([
      for f in yamldecode(base64decode(linode_instance.replacement.metadata[0].user_data)).write_files : f
      if f.path == "/usr/local/sbin/platform-gateway-first-install" && f.permissions == "0700" &&
      f.content == file("../../../scripts/gateway/replacement-first-install")
    ]) == 1
    error_message = "Install the exact fresh-host owner, not a placeholder."
  }
}
run "reject_multiline_key" {
  command = plan
  variables {
    bootstrap_public_key = "ssh-ed25519 AAAA test\nssh-ed25519 AAAA other"
  }
  expect_failures = [var.bootstrap_public_key]
}
run "reject_short_state_key" {
  command = plan
  variables {
    state_passphrase = "short"
  }
  expect_failures = [var.state_passphrase]
}
