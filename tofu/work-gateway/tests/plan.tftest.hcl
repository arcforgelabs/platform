mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
  }
  # Same-name connections exercise the actual root fail-closed guard.
  # Full nullable objects prevent randomized mock values in nested config.
  mock_data "cloudflare_zero_trust_access_identity_providers" {
    defaults = {
      result = [
        { id = "idp-arcforge", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/auth", authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/certs", claims = null, client_id = "cloudflare-access", client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = "email", enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = true, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = ["openid", "email", "profile"], sign_request = null, sso_target_url = null, support_groups = null, token_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/token", use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-private-issuer", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = "https://staff.tailnet.example/realms/staff/protocol/openid-connect/auth", authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = "https://staff.tailnet.example/realms/staff/protocol/openid-connect/certs", claims = null, client_id = "cloudflare-access", client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = "email", enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = true, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = ["openid", "email", "profile"], sign_request = null, sso_target_url = null, support_groups = null, token_url = "https://staff.tailnet.example/realms/staff/protocol/openid-connect/token", use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
      ]
    }
  }
  mock_resource "cloudflare_zero_trust_tunnel_cloudflared" {
    defaults = { id = "11111111-2222-3333-4444-555555555555" }
  }
  mock_resource "cloudflare_zero_trust_access_application" {
    defaults = { aud = "aud-tag-for-test" }
  }
}

# Plan-only contract tests. No provider calls or live credentials.
mock_provider "vultr" {}
mock_provider "tailscale" {
  mock_resource "tailscale_tailnet_key" {
    defaults = { key = "synthetic-one-time-join-key" }
  }
}


variables {
  widget_hostname            = "synthetic-team-widgets.arcforge.space"
  staff_identity_provider_id = "idp-arcforge"
  staff                      = { emails = ["operator@arcforge.au", "member@arcforge.au"] }
  support_email              = "operator@arcforge.au"
  state_passphrase           = "synthetic-state-passphrase-32-characters"
  gateway_ssh_public_key     = "ssh-ed25519 AAAATESTKEY gateway-test"
}

run "work_host_plan" {
  command = plan

  assert {
    condition     = data.cloudflare_zone.gateway.filter.name == "arcforge.space"
    error_message = "Team DNS must use the arcforge.space zone, without moving the public IdP."
  }

  assert {
    condition     = vultr_bare_metal_server.work.label == "prod-arc-haven-02" && vultr_bare_metal_server.work.region == "syd" && vultr_bare_metal_server.work.plan == "vbm-6c-32gb-amd" && vultr_bare_metal_server.work.os_id == 2760
    error_message = "The default server must match the approved Sydney bare metal plan and Ubuntu 26.04."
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

run "private_issuer_is_refused" {
  command = plan
  variables { staff_identity_provider_id = "idp-private-issuer" }
  expect_failures = [cloudflare_zero_trust_access_group.support]
}

run "guests_are_disabled" {
  command = plan
  variables { staff = { emails = ["operator@arcforge.au", "guest@example.com"] } }
  expect_failures = [var.staff]
}

run "wildcard_is_not_staff" {
  command = plan
  variables { staff = { emails = ["operator@arcforge.au", "*@arcforge.au"] } }
  expect_failures = [var.staff]
}

run "support_cannot_bypass_staff" {
  command = plan
  variables { support_email = "outsider@arcforge.au" }
  expect_failures = [var.support_email]
}

run "shared_widget_origin_is_refused" {
  command = plan
  variables { widget_hostname = "team.arcforge.space" }
  expect_failures = [var.widget_hostname]
}

run "tier_zero_is_not_staff" {
  command = plan
  variables { staff = { emails = ["operator@arcforge.au", "identity@arcforge.au"] } }
  expect_failures = [var.staff]
}

run "old_gateway_domain_is_refused" {
  command = plan
  variables { hostname = "team.arcforge.au" }
  expect_failures = [var.hostname]
}

run "other_managed_gateway_is_refused" {
  command = plan
  variables { hostname = "other.arcforge.space" }
  expect_failures = [var.hostname]
}

run "old_zone_is_refused" {
  command = plan
  variables { zone_name = "arcforge.au" }
  expect_failures = [var.zone_name]
}

run "old_widget_zone_is_refused" {
  command = plan
  variables { widget_hostname = "widgets.arcforge.au" }
  expect_failures = [var.widget_hostname]
}

run "malformed_widget_label_is_refused" {
  command = plan
  variables { widget_hostname = "-widgets.arcforge.space" }
  expect_failures = [var.widget_hostname]
}

run "nested_widget_label_is_refused" {
  command = plan
  variables { widget_hostname = "nested.widgets.arcforge.space" }
  expect_failures = [var.widget_hostname]
}

run "overlong_widget_label_is_refused" {
  command = plan
  variables { widget_hostname = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.arcforge.space" }
  expect_failures = [var.widget_hostname]
}

run "account_access_admits_the_arc_forge_account" {
  command = plan
  variables { account_access = true }

  assert {
    condition     = length(output.gateway_config.staff.emails) == 0 && output.gateway_config.box.account == one(regexall("(?m)^ *internal_account_id *= *\"(c[0-9a-hjkmnp-tv-z]{5})\" *$", file("../keycloak/internal.tf")))[0] && output.gateway_config.box.id == "bvmb6e"
    error_message = "The run reads the user list from the box's Keycloak groups, not from this stack."
  }
}

run "explicit_staff_list_by_default" {
  command = plan

  assert {
    condition     = !contains(keys(output.gateway_config), "box") && output.gateway_config.staff.emails == tolist(["operator@arcforge.au", "member@arcforge.au"])
    error_message = "Off by default: the explicit staff list, with no box."
  }
}
