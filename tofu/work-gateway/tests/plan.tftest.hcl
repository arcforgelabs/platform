# Plan-only contract tests. No provider calls or live credentials.
mock_provider "vultr" {}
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
    condition     = vultr_bare_metal_server.work.label == "prod-arc-haven-02" && vultr_bare_metal_server.work.region == "syd" && vultr_bare_metal_server.work.plan == "vbm-6c-32gb-amd" && vultr_bare_metal_server.work.os_id == 2760
    error_message = "The default server must match the approved Sydney bare metal plan and Ubuntu 26.04 (platform#792)."
  }
  assert {
    condition     = vultr_bare_metal_server.work.mdisk_mode == "raid1"
    error_message = "Mirror the two disks (RAID 1), so one disk fault does not lose Arc's state."
  }
  assert {
    condition     = tailscale_tailnet_key.join.tags == toset(["tag:openclaw-gateway"]) && !tailscale_tailnet_key.join.reusable && !tailscale_tailnet_key.join.ephemeral && tailscale_tailnet_key.join.preauthorized && tailscale_tailnet_key.join.expiry == 14400 && tailscale_tailnet_key.join.recreate_if_invalid == "never"
    error_message = "Join once with Haven's tag. Do not rotate a spent key on routine plans."
  }
  assert {
    condition     = output.fqdn == "prod-arc-haven-02.tail652898.ts.net"
    error_message = "Operators need the recorded tailnet name."
  }
}

run "first_boot_access" {
  command = plan

  assert {
    condition     = yamldecode(vultr_bare_metal_server.work.user_data).disable_root && !yamldecode(vultr_bare_metal_server.work.user_data).ssh_pwauth && yamldecode(vultr_bare_metal_server.work.user_data).users[0].name == "arcforge" && yamldecode(vultr_bare_metal_server.work.user_data).users[0].ssh_authorized_keys == ["ssh-ed25519 AAAATESTKEY gateway-test"]
    error_message = "Only the arcforge admin gets the supplied public key. Root and password login must stay off."
  }
  assert {
    condition = one([
      for f in yamldecode(vultr_bare_metal_server.work.user_data).write_files :
      strcontains(f.content, "Port 2222") && strcontains(f.content, "PermitRootLogin no") && strcontains(f.content, "PasswordAuthentication no") if f.path == "/etc/ssh/sshd_config.d/10-arcforge.conf"
    ])
    error_message = "OpenSSH must use port 2222 without root or password login."
  }
  assert {
    condition = one([
      for f in yamldecode(vultr_bare_metal_server.work.user_data).write_files :
      f.permissions == "0600" && f.content == "synthetic-one-time-join-key" if f.path == "/run/tailscale-join.key"
    ])
    error_message = "The temporary join key file must be private."
  }
  assert {
    condition = one([
      for f in yamldecode(vultr_bare_metal_server.work.user_data).write_files :
      strcontains(f.content, "policy drop;") && strcontains(f.content, "iifname \"tailscale0\" tcp dport 2222 accept") if f.path == "/etc/nftables.conf"
    ])
    error_message = "The host firewall must drop inbound traffic except the tailnet OpenSSH path."
  }
  assert {
    condition = one([
      for f in yamldecode(vultr_bare_metal_server.work.user_data).write_files :
      strcontains(f.content, "--advertise-tags=tag:openclaw-gateway --ssh=false") &&
      strcontains(f.content, "--hostname=prod-arc-haven-02") &&
      strcontains(f.content, "prod-arc-haven-02.tail652898.ts.net") &&
      strcontains(f.content, "resolute main") &&
      strcontains(f.content, "tailscale=1.104.4") &&
      strcontains(f.content, "trap 'rm -f /run/tailscale-join.key' EXIT") if f.path == "/run/arcforge-firstboot.sh"
    ])
    error_message = "Render the pinned Ubuntu join flow, with Tailscale SSH off and key cleanup on failure."
  }
}

run "root_owned_layout_observer" {
  command = plan

  assert {
    condition = one([
      for f in yamldecode(vultr_bare_metal_server.work.user_data).write_files :
      f.owner == "root:root" && f.permissions == "0700" && f.content == file("${path.module}/collect-layout.py") if f.path == "/usr/local/libexec/platform-team-layout"
    ])
    error_message = "First boot must install the exact reviewed collector as a root-owned fixed command."
  }
  assert {
    condition = one([
      for f in yamldecode(vultr_bare_metal_server.work.user_data).write_files :
      f.owner == "root:root" && f.permissions == "0600" && f.content == "${filesha256("${path.module}/collect-layout.py")}  /usr/local/libexec/platform-team-layout\n" if f.path == "/etc/arcforge/team-layout.sha256"
    ])
    error_message = "The root-owned collector digest must bind the provisioned bytes."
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

run "reject_other_tag" {
  command = plan
  variables { tailnet_tag = "tag:customer" }
  expect_failures = [var.tailnet_tag]
}
