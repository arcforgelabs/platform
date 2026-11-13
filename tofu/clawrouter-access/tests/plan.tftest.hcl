# Plans the stack against a fake provider: no credential, no network. Run
# from tofu/clawrouter-access:
#   tofu init -backend=false && tofu test

mock_provider "cloudflare" {
  mock_data "cloudflare_zero_trust_access_identity_providers" {
    defaults = {
      result = [
        { id = "idp-otp", type = "onetimepin", name = "One-time PIN", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-arcforge", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
      ]
    }
  }
}

variables {
  state_passphrase = "test-passphrase-that-is-long-enough-000"
}

run "people_door_needs_sign_in_group_and_security_key" {
  command = plan

  assert {
    condition     = cloudflare_zero_trust_access_policy.admins.decision == "allow" && length(cloudflare_zero_trust_access_policy.admins.require) == 2
    error_message = "A person needs the admin group AND the security key factor."
  }

  assert {
    condition     = anytrue([for r in cloudflare_zero_trust_access_policy.admins.require : try(r.oidc.claim_name == "amr" && r.oidc.claim_value == "hwk", false)])
    error_message = "The router admin level needs a hardware security key."
  }

  assert {
    condition     = cloudflare_zero_trust_access_application.people.allowed_idps == toset(["idp-arcforge"]) && length(cloudflare_zero_trust_access_application.people.policies) == 1
    error_message = "Only Arc Forge sign-in, and only the admins policy, open the dashboard."
  }

  assert {
    condition     = length(cloudflare_zero_trust_access_application.people.destinations) == 4 && cloudflare_zero_trust_access_application.people.domain == "clawrouter.arcforge.au/dashboard"
    error_message = "The dashboard app covers the four upstream people paths only."
  }
}

run "admin_door_is_gateway_token_or_admins" {
  command = plan

  assert {
    condition     = cloudflare_zero_trust_access_application.admin.domain == "clawrouter.arcforge.au/v1/admin" && length(cloudflare_zero_trust_access_application.admin.policies) == 2
    error_message = "The admin path has two policies: the gateway token, then the admins rule."
  }

  assert {
    condition     = cloudflare_zero_trust_access_policy.gateway.decision == "non_identity" && length(cloudflare_zero_trust_access_policy.gateway.include) == 1
    error_message = "Only the one gateway service token gets in without a person."
  }
}

run "model_calls_never_behind_the_people_door" {
  command = plan

  variables {
    people_paths = ["/v1"]
  }

  expect_failures = [var.people_paths]
}

run "factor_is_not_weakened_here" {
  command = plan

  variables {
    factor_value = "otp"
  }

  expect_failures = [var.factor_value]
}

run "plan_names_each_hand_built_app_on_host" {
  command = plan

  override_data {
    target = data.cloudflare_zero_trust_access_applications.all
    values = {
      result = [
        { allow_authenticate_via_warp = null, allow_iframe = null, allowed_idps = null, app_launcher_logo_url = null, app_launcher_visible = null, aud = null, auto_redirect_to_identity = null, bg_color = null, cors_headers = null, custom_deny_message = null, custom_deny_url = null, custom_non_identity_deny_url = null, custom_pages = null, destinations = [{ cidr = null, hostname = null, l4_protocol = null, mcp_server_id = null, port_range = null, type = "public", uri = "clawrouter.arcforge.au/dashboard", vnet_id = null, worker_id = null }], domain = "clawrouter.arcforge.au/dashboard", enable_binding_cookie = null, footer_links = null, header_bg_color = null, http_only_cookie_attribute = null, id = "app-old", landing_page_design = null, logo_url = null, mfa_config = null, name = "clawrouter dashboard (hand-built)", options_preflight_bypass = null, path_cookie_attribute = null, policies = [{ approval_groups = null, approval_required = null, connection_rules = null, created_at = null, decision = null, exclude = null, id = null, include = null, isolation_required = null, mfa_config = null, name = "staff", precedence = null, purpose_justification_prompt = null, purpose_justification_required = null, require = null, session_duration = null, updated_at = null }], read_service_tokens_from_header = null, saas_app = null, same_site_cookie_attribute = null, scim_config = null, self_hosted_domains = null, service_auth_401_redirect = null, session_duration = null, skip_app_launcher_login_page = null, skip_interstitial = null, tags = null, target_criteria = null, type = "self_hosted" },
        { allow_authenticate_via_warp = null, allow_iframe = null, allowed_idps = null, app_launcher_logo_url = null, app_launcher_visible = null, aud = null, auto_redirect_to_identity = null, bg_color = null, cors_headers = null, custom_deny_message = null, custom_deny_url = null, custom_non_identity_deny_url = null, custom_pages = null, destinations = [], domain = "other.arcforge.au", enable_binding_cookie = null, footer_links = null, header_bg_color = null, http_only_cookie_attribute = null, id = "app-other", landing_page_design = null, logo_url = null, mfa_config = null, name = "Another host", options_preflight_bypass = null, path_cookie_attribute = null, policies = [], read_service_tokens_from_header = null, saas_app = null, same_site_cookie_attribute = null, scim_config = null, self_hosted_domains = null, service_auth_401_redirect = null, session_duration = null, skip_app_launcher_login_page = null, skip_interstitial = null, tags = null, target_criteria = null, type = "self_hosted" },
      ]
    }
  }

  assert {
    condition     = length(local.unmanaged_apps) == 1 && local.unmanaged_apps[0].id == "app-old" && local.unmanaged_apps[0].policies == ["staff"]
    error_message = "The plan lists the hand-built app on the router's host, and only that one."
  }

  expect_failures = [check.no_hand_built_app_on_host]
}
