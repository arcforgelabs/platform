# Plans the switches as this commit holds them: what a gateway apply of it
# makes.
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
  state_passphrase = "test-passphrase-that-is-long-enough-000"
  customers_dir    = "tests/fixtures/customers"
}

# The first deployment of the console (platform#1166): the Worker from the
# bundle of this commit at its address, the order database and the runner
# API. The database is not bound and the checkout is shut until the migrate
# job has run (step 12). No account value is in the test, as in a plan with
# the plan key.
run "the_switches_as_they_stand" {
  command = plan

  assert {
    condition     = cloudflare_workers_script.console["console"].content_sha256 == filesha256("bundle/dist-worker/index.js") && cloudflare_workers_custom_domain.console["console"].hostname == "platform.arcforge.au"
    error_message = "Main deploys the Worker from bundle/ at platform.arcforge.au."
  }

  assert {
    condition     = length(cloudflare_d1_database.orders) == 1 && length(cloudflare_zero_trust_access_application.order_runner) == 1
    error_message = "Main makes the order database and the runner API."
  }

  assert {
    condition     = toset([for b in cloudflare_workers_script.console["console"].bindings : b.name]) == toset(["ASSETS", "CLAWS", "ACCESS_TEAM_DOMAIN", "ACCESS_AUD", "ACCOUNTS_URL", "RUNNER_ACCESS_AUD", "RUNNER_CLIENT_ID"])
    error_message = "The Worker gets the runner API's two values and nothing more: no order database, checkout or credits binding before the migrate job has run."
  }

  assert {
    condition     = length(cloudflare_zero_trust_access_application.checkout_public) == 0 && length(cloudflare_turnstile_widget.checkout) == 0
    error_message = "Main does not open the checkout before the migrate job has run."
  }
}
