# Plans the switches as main holds them: what a gateway apply makes now.
# tests/plan.tftest.hcl tests each switch on and off. Run from tofu/console:
#   tofu init -backend=false && tofu test

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
  }
  mock_data "cloudflare_zero_trust_access_identity_providers" {
    defaults = {
      result = [
        { id = "idp-arcforge", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
      ]
    }
  }
}

variables {
  state_passphrase   = "test-passphrase-that-is-long-enough-000"
  customers_dir      = "tests/fixtures/customers"
  console_bundle_dir = "tests/fixtures/bundle"
}

# Step 9 of platform#1166 turned on order_db and order_runner_api. The
# database is not bound and the checkout is shut until the migrate job has
# run (step 12).
run "the_switches_as_they_stand" {
  command = plan

  assert {
    condition     = length(cloudflare_d1_database.orders) == 1 && length(cloudflare_zero_trust_access_application.order_runner) == 1 && contains([for b in cloudflare_workers_script.console["console"].bindings : b.name], "RUNNER_ACCESS_AUD")
    error_message = "Main makes the order database and the runner API."
  }

  assert {
    condition     = !contains([for b in cloudflare_workers_script.console["console"].bindings : b.name], "CHECKOUT_DB") && length(cloudflare_zero_trust_access_application.checkout_public) == 0 && length(cloudflare_turnstile_widget.checkout) == 0
    error_message = "Main does not bind the order database or open the checkout before the migrate job has run."
  }

  assert {
    condition     = !contains([for b in cloudflare_workers_script.console["console"].bindings : b.name], "CREDITS_MODE")
    error_message = "Main gives the Worker no credits binding: credits are sandbox only."
  }
}
