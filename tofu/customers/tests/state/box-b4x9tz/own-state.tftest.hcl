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

# The file has two boxes: the team server c7k2mq and the standard box b4x9tz.
run "the_own_state_of_a_box_holds_only_that_box" {
  command = plan

  assert {
    condition     = terraform.workspace == "box-b4x9tz"
    error_message = "Run this folder with TF_WORKSPACE=box-b4x9tz."
  }

  assert {
    condition     = keys(module.gateway) == ["b4x9tz"] && length(module.team_server) == 0
    error_message = "The own state of b4x9tz plans b4x9tz and no other box of the file."
  }

  assert {
    condition     = length(cloudflare_zero_trust_access_group.support) == 0 && length(cloudflare_zero_trust_access_service_token.build) == 0
    error_message = "The own state of a box makes neither shared resource."
  }

  assert {
    condition     = local.support_group_id == "grp-support-shared" && local.build_token_id == "svc-token-shared"
    error_message = "The box takes the shared group and the build token by their exact names."
  }

  assert {
    condition     = keys(output.gateways) == ["b4x9tz"] && output.gateways["b4x9tz"].account == "c7k2mq" && output.gateways["b4x9tz"].hostname == "b4x9tz.arcforge.space"
    error_message = "The state lists only its own box, with the same names as in the shared state."
  }

  assert {
    condition     = output.build_service_token == null
    error_message = "Only the shared state gives the build token."
  }
}

run "a_box_of_the_shared_state_has_no_own_state" {
  command = plan

  variables {
    shared_state_boxes = ["b4x9tz"]
  }

  expect_failures = [data.cloudflare_zone.space]
}

run "canary_reads_the_support_group_without_the_shared_build_token" {
  command = plan
  variables {
    runner_canary_access = { account = "c7k2mq", slot = "b4x9tz" }
  }

  assert {
    condition     = local.support_group_id == "grp-support-shared" && length(data.cloudflare_zero_trust_access_service_tokens.shared) == 0
    error_message = "The canary must use its own Access token and leave the existing support group reference intact."
  }
}

run "canary_cannot_select_a_different_account" {
  command = plan
  variables {
    runner_canary_access = { account = "c99999", slot = "b4x9tz" }
  }

  expect_failures = [data.cloudflare_zone.space]
}

# A box that is not in any file: its state plans nothing (and, with a box in
# the state, would plan to remove it, the same as a removed file today).
run "a_state_with_no_box_in_the_files_plans_no_box" {
  command = plan

  variables {
    customers_dir = "tests/fixtures/one"
  }

  assert {
    condition     = length(module.gateway) == 0 && length(module.team_server) == 0
    error_message = "No box of another state is planned here."
  }
}

run "retired_bucket_stays_out_of_this_box" {
  command = plan
  assert {
    condition     = length(cloudflare_r2_bucket.retired_c0test) == 0
    error_message = "This box must not manage the retained c0test bucket."
  }
}
