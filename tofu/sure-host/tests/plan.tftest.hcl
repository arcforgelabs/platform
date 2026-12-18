mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
  }
  mock_data "cloudflare_zero_trust_access_identity_providers" {
    defaults = { result = [
      { id = "idp-sign-in", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
      { id = "idp-step-up", type = "oidc", name = "Arc Forge step-up", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
    ] }
  }
  mock_data "cloudflare_zero_trust_tunnel_cloudflared_token" {
    defaults = { token = "eyJhIjoiZmFrZSJ9" }
  }
  mock_resource "cloudflare_zero_trust_tunnel_cloudflared" {
    defaults = { id = "11111111-2222-3333-4444-555555555555" }
  }
  mock_resource "cloudflare_zero_trust_access_application" {
    defaults = { aud = "aud0000000000000000000000000000000000000000000000000000000000000" }
  }
}

mock_provider "vultr" {}

mock_provider "tailscale" {
  mock_resource "tailscale_tailnet_key" {
    defaults = { key = "tskey-auth-kTEST-notreal" }
  }
}

# Plan mode leaves computed values unknown; these make the user data known.
override_resource {
  target = tailscale_tailnet_key.join
  values = { id = "k1", key = "tskey-auth-kTEST-notreal" }
}

override_resource {
  target = cloudflare_zero_trust_tunnel_cloudflared.sure
  values = { id = "11111111-2222-3333-4444-555555555555" }
}

override_resource {
  target = cloudflare_zero_trust_access_application.sure
  values = { aud = "aud0000000000000000000000000000000000000000000000000000000000000" }
}

override_data {
  target = data.cloudflare_zero_trust_tunnel_cloudflared_token.sure
  values = { token = "eyJhIjoiZmFrZSJ9" }
}

variables {
  state_passphrase       = "synthetic-state-passphrase-32-characters"
  gateway_ssh_public_key = "ssh-ed25519 AAAATEST operator"
  sure_owner_email       = "sure-owner@example.invalid"
}

run "private_single_user_service" {
  command = plan

  assert {
    condition = (
      vultr_instance.sure.region == "syd" &&
      vultr_instance.sure.plan == "vc2-2c-4gb" &&
      vultr_instance.sure.backups == "disabled" &&
      vultr_instance.sure.firewall_group_id == vultr_firewall_group.sure.id &&
      !vultr_instance.sure.enable_ipv6
    )
    error_message = "Sure needs one dedicated IPv4 instance in Sydney on its no-inbound firewall."
  }

  assert {
    condition = (
      cloudflare_dns_record.finance.name == "money.arcforge.au" &&
      cloudflare_dns_record.finance.proxied &&
      cloudflare_zero_trust_access_application.sure.auto_redirect_to_identity &&
      one(cloudflare_zero_trust_access_application.sure.allowed_idps) == "idp-sign-in"
    )
    error_message = "The money hostname must redirect to the Arc Forge sign-in provider."
  }

  assert {
    condition = (
      cloudflare_zero_trust_access_policy.owner.decision == "allow" &&
      one(cloudflare_zero_trust_access_policy.owner.include).email.email == var.sure_owner_email &&
      length(cloudflare_zero_trust_access_application.sure.policies) == 1
    )
    error_message = "Only the owner's exact email can use Sure."
  }

  assert {
    condition = (
      length(cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress) == 5 &&
      cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress[0].origin_request == null &&
      cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress[1].service == "http://127.0.0.1:3000" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress[1].origin_request.access.required &&
      one(cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress[1].origin_request.access.aud_tag) == cloudflare_zero_trust_access_application.sure.aud &&
      cloudflare_dns_record.personal.name == "personal-money.arcforge.au" &&
      cloudflare_dns_record.personal.proxied &&
      cloudflare_zero_trust_access_application.personal.auto_redirect_to_identity &&
      one(cloudflare_zero_trust_access_application.personal.allowed_idps) == "idp-sign-in" &&
      one(cloudflare_zero_trust_access_application.personal.policies).id == cloudflare_zero_trust_access_policy.owner.id &&
      one(cloudflare_zero_trust_access_application.personal_mcp.policies).id == cloudflare_zero_trust_access_policy.mcp_client.id &&
      toset([for d in cloudflare_zero_trust_access_application.personal_mcp.destinations : d.uri]) == toset([for path in local.mcp_client_paths : "personal-money.arcforge.au${path}"]) &&
      cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress[2].hostname == cloudflare_dns_record.personal.name &&
      cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress[2].service == "http://127.0.0.1:3001" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress[2].origin_request == null &&
      cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress[2].path == cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress[0].path &&
      cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress[3].hostname == cloudflare_dns_record.personal.name &&
      cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress[3].service == "http://127.0.0.1:3001" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress[3].origin_request.access.required &&
      one(cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress[3].origin_request.access.aud_tag) == cloudflare_zero_trust_access_application.personal.aud &&
      cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress[4].service == "http_status:404"
    )
    error_message = "Each exact MCP route must precede its owner-only browser route with a final 404."
  }

  assert {
    condition = (
      cloudflare_zero_trust_access_policy.mcp_client.decision == "bypass" &&
      toset([for destination in cloudflare_zero_trust_access_application.mcp_client.destinations : destination.uri]) == toset([
        "money.arcforge.au/.well-known/oauth-authorization-server",
        "money.arcforge.au/.well-known/oauth-protected-resource",
        "money.arcforge.au/.well-known/oauth-protected-resource/mcp",
        "money.arcforge.au/mcp",
        "money.arcforge.au/oauth/token",
        "money.arcforge.au/register",
      ]) &&
      alltrue([for path in local.mcp_client_paths :
        can(regex(cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress[0].path, path))
      ]) &&
      alltrue([for path in ["/", "/transactions", "/oauth/authorize", "/auth/openid_connect/callback", "/mcp/", "/mcp-extra", "/api/v1/accounts"] :
        !can(regex(cloudflare_zero_trust_tunnel_cloudflared_config.sure.config.ingress[0].path, path))
      ])
    )
    error_message = "Only the exact non-browser MCP protocol paths can use Sure's native OAuth without a Cloudflare Access cookie."
  }

  assert {
    condition = (
      length(regexall("(?m)^ +ports:", local.first_boot.compose)) == 1 &&
      strcontains(local.first_boot.compose, "127.0.0.1:3000:3000") &&
      strcontains(local.first_boot.compose, "/etc/sure/oidc.env")
    )
    error_message = "Only the web app binds a port, and it requires the separately installed secret."
  }

  assert {
    condition = alltrue([for expected in [
      "ConditionFileNotEmpty=/etc/sure/oidc.env",
      "AUTH_LOCAL_LOGIN_ENABLED=false",
      "AUTH_PASSKEY_LOGIN_ENABLED=false",
      "AUTH_JIT_MODE=link_only",
      "runner /opt/sure/bind-owner.rb",
      "path: /usr/local/sbin/sure-activate",
      "ONBOARDING_STATE=closed",
      "OIDC_BUTTON_LABEL=Sign in with Arc Forge",
      "OIDC_REDIRECT_URI=https://money.arcforge.au/auth/openid_connect/callback",
      ] : strcontains(templatefile("cloud-init.yaml.tftpl", merge(local.first_boot, {
        authkey = "tskey-auth-kTEST", tunnel_token = "TOKEN"
    })), expected)])
    error_message = "First boot keeps local registration closed and enables only Arc Forge sign-in once provisioned."
  }
}
