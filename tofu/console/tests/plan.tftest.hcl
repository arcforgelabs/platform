# Plans the stack against a fake provider: no credential, no network. Run
# from tofu/console:
#   tofu init -backend=false && tofu test

mock_provider "cloudflare" {
  mock_data "cloudflare_zero_trust_access_identity_providers" {
    defaults = {
      result = [
        { id = "idp-otp", type = "onetimepin", name = "One-time PIN", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-zitadel", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
      ]
    }
  }
}

variables {
  state_passphrase = "test-passphrase-that-is-long-enough-000"
  customers_dir    = "tests/fixtures"
}

run "console_behind_arc_forge_sign_in" {
  command = plan

  assert {
    condition     = cloudflare_zero_trust_access_application.console.domain == "console.arcforge.au" && cloudflare_zero_trust_access_application.console.allowed_idps == toset(["idp-zitadel"]) && cloudflare_zero_trust_access_application.console.auto_redirect_to_identity
    error_message = "The console signs in only through Arc Forge sign-in, with no chooser."
  }

  assert {
    condition     = length(cloudflare_zero_trust_access_policy.signed_in.include) == 1 && alltrue([for r in cloudflare_zero_trust_access_policy.signed_in.include : r.login_method.id == "idp-zitadel"])
    error_message = "The console lets in only people who signed in through Arc Forge sign-in."
  }
}

run "claw_list_from_customer_files" {
  command = plan

  assert {
    condition = jsondecode(cloudflare_workers_kv.claws.value) == [
      { name = "acme", label = "Acme", hostname = "acme.arcforge.space", emails = [], email_domains = ["acme.example"], groups = ["claw:acme"] },
      { name = "beta", label = "Beta", hostname = "beta.arcforge.space", emails = ["ann@beta.example"], email_domains = [], groups = ["claw:beta"] },
    ]
    error_message = "The claw list holds each customer file's name, address, staff and group."
  }

  assert {
    condition     = cloudflare_workers_kv.claws.key_name == "claws" && !strcontains(cloudflare_workers_kv.claws.value, "support@example.com")
    error_message = "Key claws; Arc Forge support addresses stay out of the list."
  }
}
