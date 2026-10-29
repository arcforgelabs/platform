# Plan-only contract tests. No provider calls or live credentials.
mock_provider "vultr" {
  mock_resource "vultr_firewall_group" {
    defaults = { id = "11111111-2222-3333-4444-555555555555" }
  }
}
mock_provider "tailscale" {
  mock_resource "tailscale_tailnet_key" {
    defaults = { key = "synthetic-one-time-join-key" }
  }
}

variables {
  state_passphrase       = "synthetic-state-passphrase-32-characters"
  gateway_ssh_public_key = "ssh-ed25519 AAAATESTKEY gateway-test"
}

run "work_host_plan" {
  command = plan

  assert {
    condition     = vultr_instance.work.label == "prod-forge-work" && vultr_instance.work.region == "syd" && vultr_instance.work.plan == "vx1-g-4c-16g-240s" && vultr_instance.work.os_id == 2760
    error_message = "The default host must match the approved Sydney VX1 host and Ubuntu 26.04."
  }
  assert {
    condition     = vultr_instance.work.firewall_group_id == "11111111-2222-3333-4444-555555555555" && vultr_instance.work.backups == "disabled"
    error_message = "Attach the closed firewall at creation. Do not copy runtime secrets into provider backups."
  }
  assert {
    condition     = tailscale_tailnet_key.join.tags == toset(["tag:customer"]) && !tailscale_tailnet_key.join.reusable && !tailscale_tailnet_key.join.ephemeral && tailscale_tailnet_key.join.preauthorized && tailscale_tailnet_key.join.expiry == 3600 && tailscale_tailnet_key.join.recreate_if_invalid == "never"
    error_message = "Join once with the current host tag. Do not rotate a spent key on routine plans."
  }
  assert {
    condition     = output.fqdn == "prod-forge-work.tail652898.ts.net"
    error_message = "Operators need the recorded tailnet name."
  }
}

run "first_boot_access" {
  command = plan

  assert {
    condition     = yamldecode(vultr_instance.work.user_data).disable_root && !yamldecode(vultr_instance.work.user_data).ssh_pwauth && yamldecode(vultr_instance.work.user_data).users[0].name == "arcforge" && yamldecode(vultr_instance.work.user_data).users[0].ssh_authorized_keys == ["ssh-ed25519 AAAATESTKEY gateway-test"]
    error_message = "Only the arcforge admin gets the supplied public key. Root and password login must stay off."
  }
  assert {
    condition = one([
      for f in yamldecode(vultr_instance.work.user_data).write_files :
      strcontains(f.content, "Port 2222") && strcontains(f.content, "PermitRootLogin no") && strcontains(f.content, "PasswordAuthentication no") if f.path == "/etc/ssh/sshd_config.d/10-arcforge.conf"
    ])
    error_message = "OpenSSH must use port 2222 without root or password login."
  }
  assert {
    condition = one([
      for f in yamldecode(vultr_instance.work.user_data).write_files :
      f.permissions == "0600" && f.content == "synthetic-one-time-join-key" if f.path == "/run/tailscale-join.key"
    ])
    error_message = "The temporary join key file must be private."
  }
  assert {
    condition = one([
      for f in yamldecode(vultr_instance.work.user_data).write_files :
      strcontains(f.content, "policy drop;") && strcontains(f.content, "iifname \"tailscale0\" tcp dport 2222 accept") if f.path == "/etc/nftables.conf"
    ])
    error_message = "The host firewall must drop inbound traffic except the tailnet OpenSSH path."
  }
  assert {
    condition = one([
      for f in yamldecode(vultr_instance.work.user_data).write_files :
      strcontains(f.content, "--advertise-tags=tag:customer --ssh=false") &&
      strcontains(f.content, "--hostname=prod-forge-work") &&
      strcontains(f.content, "prod-forge-work.tail652898.ts.net") &&
      strcontains(f.content, "resolute main") &&
      strcontains(f.content, "tailscale=1.104.4") &&
      strcontains(f.content, "trap 'rm -f /run/tailscale-join.key' EXIT") if f.path == "/run/arcforge-firstboot.sh"
    ])
    error_message = "Render the pinned Ubuntu join flow, with Tailscale SSH off and key cleanup on failure."
  }
}

run "reject_other_host" {
  command = plan
  variables { label = "prod-other-host" }
  expect_failures = [var.label]
}

run "reject_multiline_public_key" {
  command = plan
  variables { gateway_ssh_public_key = "ssh-ed25519 AAAATESTKEY gateway\n  - injected" }
  expect_failures = [var.gateway_ssh_public_key]
}
