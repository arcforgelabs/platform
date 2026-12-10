# Runs the stack against fake providers: no credential, no network. Run
# from tofu/customers:
#   tofu init -backend=false && tofu test
# It proves the team server module alone (modules/team-server).

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
  }
  mock_data "cloudflare_zero_trust_access_identity_providers" {
    defaults = {
      result = [
        { id = "idp-google", type = "google", name = "Google", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-otp", type = "onetimepin", name = "One-time PIN", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-arcforge", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
      ]
    }
  }
  mock_resource "cloudflare_zero_trust_tunnel_cloudflared" {
    defaults = { id = "11111111-2222-3333-4444-555555555555" }
  }
  mock_resource "cloudflare_zero_trust_access_application" {
    defaults = { aud = "aud-tag-for-test" }
  }
  mock_resource "cloudflare_zero_trust_access_service_token" {
    defaults = { id = "svc-token-build" }
  }
  mock_data "cloudflare_zero_trust_tunnel_cloudflared_token" {
    defaults = { token = "eyJhIjoic3ludGhldGljLXR1bm5lbC10b2tlbiJ9" }
  }
}

mock_provider "vultr" {
  mock_resource "vultr_bare_metal_server" {
    defaults = { id = "metal-0001", main_ip = "192.0.2.10" }
  }
}


# A team server: the order runner writes build for it. It is
# a customer box with the same names and edge, on one bare metal host with
# no tailnet. The standard box beside it stays a Linode.

# The host itself: fixed size, mirrored disks, and a first boot with no
# tailnet, no inbound rule and the tunnel as the only way in.
# The edge is replaced by fixed values: its tunnel token comes from a random
# secret, so the first-boot data would be unknown in a plan.
run "team_server_host_first_boot" {
  command = apply

  override_module {
    target = module.edge
    outputs = {
      host_secrets       = { tunnel_token = "eyJhIjoic3ludGhldGljLXR1bm5lbC10b2tlbiJ9" }
      tunnel_id          = "11111111-2222-3333-4444-555555555555"
      access_app_id      = "app"
      access_aud         = "aud-tag-for-test"
      backup_bucket      = "b4x9tz-gw-backups"
      ssh_ca_public_key  = "ecdsa-sha2-nistp256 AAAATEST ca"
      support_open       = false
      support_ssh_expiry = null
    }
  }

  module {
    source = "../modules/team-server"
  }

  variables {
    client_id              = "c7k2mq"
    box_id                 = "b4x9tz"
    login                  = "arcforge"
    agent_name             = "Acme"
    support_group_id       = "grp-support"
    account_id             = "acct0000000000000000000000000000"
    zone_id                = "zone0000000000000000000000000000"
    zone_name              = "arcforge.space"
    team_name              = "arcforgelabs"
    identity_provider_id   = "idp-arcforge"
    build_service_token_id = "svc-token-build"
    gateway_ssh_public_key = "ssh-ed25519 AAAATEST gateway"
  }

  assert {
    condition = (
      vultr_bare_metal_server.gateway[0].label == "prod-gw-b4x9tz-01" &&
      vultr_bare_metal_server.gateway[0].plan == "vbm-6c-32gb-amd" &&
      vultr_bare_metal_server.gateway[0].region == "syd" &&
      vultr_bare_metal_server.gateway[0].mdisk_mode == "raid1" &&
      vultr_bare_metal_server.gateway[0].enable_ipv6 == false &&
      toset(vultr_bare_metal_server.gateway[0].tags) == toset(["customer", "env:prod", "role:gw", "client:c7k2mq", "box:b4x9tz"])
    )
    error_message = "A team server is one fixed bare metal size in Sydney with mirrored disks and the customer tags."
  }
  assert {
    condition = (
      yamldecode(vultr_bare_metal_server.gateway[0].user_data).disable_root &&
      !yamldecode(vultr_bare_metal_server.gateway[0].user_data).ssh_pwauth &&
      yamldecode(vultr_bare_metal_server.gateway[0].user_data).users[0].ssh_authorized_keys == ["ssh-ed25519 AAAATEST gateway"]
    )
    error_message = "Only the gateway's deploy key signs in, as arcforge, with no root and no password."
  }
  assert {
    condition     = !strcontains(lower(vultr_bare_metal_server.gateway[0].user_data), "tailscale")
    error_message = "A team server never installs Tailscale or joins a tailnet at first boot."
  }
  assert {
    condition = one([
      for f in yamldecode(vultr_bare_metal_server.gateway[0].user_data).write_files :
      strcontains(f.content, "policy drop;") && !strcontains(f.content, "dport") && !strcontains(f.content, "flush ruleset")
      if f.path == "/etc/nftables.conf"
    ])
    error_message = "The host firewall drops all inbound traffic and opens no port."
  }
  assert {
    condition = toset([
      for f in yamldecode(vultr_bare_metal_server.gateway[0].user_data).write_files : f.path
      ]) == toset([
      "/etc/ssh/sshd_config.d/10-arcforge.conf",
      "/etc/systemd/system/ssh.socket.d/10-arcforge.conf",
      "/etc/nftables.conf",
      "/etc/arcforge/metadata-guard.nft",
      "/etc/systemd/system/arcforge-metadata-guard.service",
      "/etc/cloudflared/token",
      "/etc/systemd/system/cloudflared.service",
      "/run/arcforge-firstboot.sh",
    ])
    error_message = "First boot writes only the sign-in, firewall, metadata guard and tunnel files."
  }
  assert {
    condition = one([
      for f in yamldecode(vultr_bare_metal_server.gateway[0].user_data).write_files :
      f.permissions == "0600" && f.content == "eyJhIjoic3ludGhldGljLXR1bm5lbC10b2tlbiJ9"
      if f.path == "/etc/cloudflared/token"
    ])
    error_message = "The tunnel token is a root-only file."
  }
}

run "team_server_archive_keeps_edge" {
  command = apply

  override_module {
    target = module.edge
    outputs = {
      host_secrets       = { tunnel_token = "eyJhIjoic3ludGhldGljLXR1bm5lbC10b2tlbiJ9" }
      tunnel_id          = "11111111-2222-3333-4444-555555555555"
      access_app_id      = "app"
      access_aud         = "aud-tag-for-test"
      backup_bucket      = "b4x9tz-gw-backups"
      ssh_ca_public_key  = "ecdsa-sha2-nistp256 AAAATEST ca"
      support_open       = false
      support_ssh_expiry = null
    }
  }

  module {
    source = "../modules/team-server"
  }

  variables {
    archived               = true
    client_id              = "c7k2mq"
    box_id                 = "b4x9tz"
    login                  = "arcforge"
    agent_name             = "Acme"
    support_group_id       = "grp-support"
    account_id             = "acct0000000000000000000000000000"
    zone_id                = "zone0000000000000000000000000000"
    zone_name              = "arcforge.space"
    team_name              = "arcforgelabs"
    identity_provider_id   = "idp-arcforge"
    build_service_token_id = "svc-token-build"
    gateway_ssh_public_key = "ssh-ed25519 AAAATEST gateway"
  }

  assert {
    condition     = length(vultr_bare_metal_server.gateway) == 0 && output.server_id == null && length(output.public_ips) == 0
    error_message = "An archived team server has no billable bare-metal host."
  }

  assert {
    condition     = output.host == "prod-gw-b4x9tz-01" && output.backup_bucket == "b4x9tz-gw-backups" && output.tunnel_id == "11111111-2222-3333-4444-555555555555"
    error_message = "The archived agent keeps its name, Cloudflare tunnel, and backup bucket."
  }
}
