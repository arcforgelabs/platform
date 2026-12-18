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
  customers_dir           = "tests/fixtures/team-server"
}

# The same file as tests/state/box-b4x9tz: here the state of its team server.
run "the_own_state_of_a_team_server_holds_only_that_host" {
  command = plan

  assert {
    condition     = terraform.workspace == "box-c7k2mq"
    error_message = "Run this folder with TF_WORKSPACE=box-c7k2mq."
  }

  assert {
    condition     = keys(module.team_server) == ["c7k2mq"] && length(module.gateway) == 0
    error_message = "The own state of c7k2mq plans the team server and not the standard box of the same account."
  }

  assert {
    condition     = keys(output.gateways) == ["c7k2mq"] && output.gateways["c7k2mq"].hostname == "c7k2mq.arcforge.space"
    error_message = "A first box keeps the client ID as its name in its own state."
  }
}

run "retired_bucket_stays_out_of_this_box" {
  command = plan
  assert {
    condition     = length(cloudflare_r2_bucket.retired_c0test) == 0
    error_message = "This box must not manage the retained c0test bucket."
  }
}

run "managed_enrollment_only_mints_this_paid_box_token" {
  command = plan
  variables {
    managed_connector_enrollment = true
  }
  assert {
    condition     = keys(cloudflare_zero_trust_access_service_token.connector) == ["c7k2mq"] && length(cloudflare_zero_trust_access_service_token.build) == 0
    error_message = "A paid Gateway creates one connector token in its own state."
  }
  assert {
    condition     = cloudflare_zero_trust_access_service_token.connector["c7k2mq"].duration == "2160h"
    error_message = "The token must have a 90-day lifetime."
  }
}
