# The own state of one box (main.tf, One state for each box). The workspace
# names the state, so each folder of tests/state is run in the workspace of
# its name. Run from tofu/customers:
#   tofu init -backend=false
#   for d in tests/state/*; do TF_WORKSPACE="$(basename "$d")" tofu test -test-directory="$d"; done
# Fake providers: no credential, no network.

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
  }
  mock_data "cloudflare_zero_trust_access_identity_providers" {
    defaults = {
      result = [
        { id = "idp-google", type = "google", name = "Google", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-otp", type = "onetimepin", name = "One-time PIN", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "22222222-2222-2222-2222-222222222222", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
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
  mock_data "cloudflare_zero_trust_access_groups" {
    defaults = {
      result = [
        { id = "grp-other", name = "Arc Forge support (customers) old", include = [], exclude = [], require = [], is_default = [] },
        { id = "grp-support-shared", name = "Arc Forge support (customers)", include = [], exclude = [], require = [], is_default = [] },
      ]
    }
  }
  mock_data "cloudflare_zero_trust_access_service_tokens" {
    defaults = {
      result = [
        { id = "svc-token-shared", name = "Arc Forge gateway build (customers)", client_id = "svc.access", duration = "2160h", enabled = true, expires_at = "2027-02-11T00:00:00Z", leak_report_url = null, leak_reported_at = null, leak_reporter = null, tags = null },
      ]
    }
  }
  mock_data "cloudflare_zero_trust_tunnel_cloudflared_token" {
    defaults = { token = "eyJhIjoic3ludGhldGljLXR1bm5lbC10b2tlbiJ9" }
  }
}

mock_provider "linode" {
  mock_resource "linode_firewall" {
    defaults = { id = "212351051" }
  }
}
mock_provider "tailscale" {}
mock_provider "vultr" {
  mock_resource "vultr_bare_metal_server" {
    defaults = { id = "metal-0001", main_ip = "192.0.2.10" }
  }
}

variables {
  support_ssh_roster_file = "tests/fixtures/support-ssh-disabled.json"
  state_passphrase        = "test-passphrase-that-is-long-enough-000"
  linode_token            = "test"
  tailscale_oauth_client  = "tskey-client-kTEST-notreal"
  gateway_ssh_public_key  = "ssh-ed25519 AAAATEST gateway"
  customers_dir           = "tests/fixtures/reef-move"
}

run "isolated_first_host" {
  command = plan
  assert {
    condition = (
      length(output.gateways) == 0 && length(local.reef_move) == 0 &&
      length(vultr_instance.staff_stage) == 1 &&
      vultr_instance.staff_stage["brtnrg"].plan == "vx1-g-2c-8g-120s" &&
      vultr_instance.staff_stage["brtnrg"].region == "syd" &&
      vultr_block_storage.staff_stage["brtnrg"].size_gb == 40 &&
      vultr_firewall_rule.staff_stage[0].subnet == "192.0.2.1" &&
      vultr_firewall_rule.staff_stage[0].subnet_size == 32
    )
    error_message = "Stage only the approved host and disk."
  }
  assert {
    condition = (
      cloudflare_dns_record.staff_stage["brtnrg"].name == "brtnrg-01-build.arcforge.space" &&
      one(cloudflare_zero_trust_access_policy.staff_stage["brtnrg"].include).service_token.token_id == "svc-token-shared" &&
      length(cloudflare_zero_trust_access_application.staff_stage["brtnrg"].policies) == 1 &&
      [for r in cloudflare_zero_trust_tunnel_cloudflared_config.staff_stage["brtnrg"].config.ingress : r.service] == ["ssh://localhost:2222", "http_status:404"]
    )
    error_message = "Only the private build connection may be routed."
  }
}

run "browser_only" {
  command = plan
  variables {
    stage_browser = {
      hostname = "brtnrg.arcforge.space"
      app_id   = "11111111-1111-1111-1111-111111111111"
      oidc_id  = "22222222-2222-2222-2222-222222222222"
      audience = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    }
  }
  override_data {
    target = data.cloudflare_zero_trust_access_application.stage_browser
    values = {
      type         = "self_hosted"
      domain       = "brtnrg.arcforge.space"
      aud          = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      allowed_idps = ["22222222-2222-2222-2222-222222222222"]
    }
  }
  assert {
    condition = (
      [for r in cloudflare_zero_trust_tunnel_cloudflared_config.staff_stage["brtnrg"].config.ingress : r.service] == ["ssh://localhost:2222", "unix:/run/stage-2835-web.sock", "http_status:404"] &&
      cloudflare_zero_trust_tunnel_cloudflared_config.staff_stage["brtnrg"].config.ingress[1].hostname == var.stage_browser.hostname &&
      cloudflare_zero_trust_tunnel_cloudflared_config.staff_stage["brtnrg"].config.ingress[1].origin_request.access.required &&
      one(cloudflare_zero_trust_tunnel_cloudflared_config.staff_stage["brtnrg"].config.ingress[1].origin_request.access.aud_tag) == var.stage_browser.audience
    )
    error_message = "Only the approved browser route may be added."
  }
}

run "wrong_audience" {
  command = plan
  variables {
    stage_browser = {
      hostname = "brtnrg.arcforge.space"
      app_id   = "11111111-1111-1111-1111-111111111111"
      oidc_id  = "22222222-2222-2222-2222-222222222222"
      audience = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    }
  }
  override_data {
    target = data.cloudflare_zero_trust_access_application.stage_browser
    values = {
      type         = "self_hosted"
      domain       = "brtnrg.arcforge.space"
      aud          = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
      allowed_idps = ["22222222-2222-2222-2222-222222222222"]
    }
  }
  expect_failures = [data.cloudflare_zero_trust_access_application.stage_browser]
}
