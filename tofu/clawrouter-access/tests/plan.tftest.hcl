# Plans the stack against a fake provider: no credential, no network. Run
# from tofu/clawrouter-access:
#   tofu init -backend=false && tofu test

mock_provider "cloudflare" {}

variables {
  prepare_workspace_console = false
  clawrouter_staff_idp      = null
  state_passphrase          = "test-passphrase-that-is-long-enough-000"
  adopt_console             = false
}

run "only_the_staff_gateway_token_opens_the_console_app" {
  command = plan

  assert {
    condition     = cloudflare_zero_trust_access_policy.gateway.decision == "non_identity" && length(cloudflare_zero_trust_access_policy.gateway.include) == 1
    error_message = "Only the one staff gateway service token gets in."
  }

  assert {
    condition     = length(cloudflare_zero_trust_access_application.console.policies) == 1 && cloudflare_zero_trust_access_application.console.allowed_idps == null
    error_message = "No person sign-in: the app has only the gateway token policy and no login method."
  }

  assert {
    condition = toset([for d in cloudflare_zero_trust_access_application.console.destinations : d.uri]) == toset([
      "clawrouter.arcforge.au/dashboard/*", "clawrouter.arcforge.au/v1/session*", "clawrouter.arcforge.au/v1/playground/*",
      "clawrouter.arcforge.au/v1/admin/*", "clawrouter.arcforge.au/v1/oauth/callback",
    ])
    error_message = "The app keeps the five paths of the hand-built app, no more."
  }
}

run "model_calls_never_behind_the_app" {
  command = plan

  variables {
    console_paths = ["/v1/*"]
  }

  expect_failures = [var.console_paths]
}

run "plan_names_each_hand_built_app_on_host" {
  command = plan

  override_data {
    target = data.cloudflare_zero_trust_access_applications.all
    values = {
      result = [
        { allow_authenticate_via_warp = null, allow_iframe = null, allowed_idps = null, app_launcher_logo_url = null, app_launcher_visible = null, aud = null, auto_redirect_to_identity = null, bg_color = null, cors_headers = null, custom_deny_message = null, custom_deny_url = null, custom_non_identity_deny_url = null, custom_pages = null, destinations = [{ cidr = null, hostname = null, l4_protocol = null, mcp_server_id = null, port_range = null, type = "public", uri = "clawrouter.arcforge.au/dashboard", vnet_id = null, worker_id = null }], domain = "clawrouter.arcforge.au/dashboard", enable_binding_cookie = null, footer_links = null, header_bg_color = null, http_only_cookie_attribute = null, id = "app-old", landing_page_design = null, logo_url = null, mfa_config = null, name = "clawrouter dashboard (hand-built)", options_preflight_bypass = null, path_cookie_attribute = null, policies = [{ approval_groups = null, approval_required = null, connection_rules = null, created_at = null, decision = null, exclude = null, id = null, include = null, isolation_required = null, mfa_config = null, name = "staff", precedence = null, purpose_justification_prompt = null, purpose_justification_required = null, require = null, session_duration = null, updated_at = null }], read_service_tokens_from_header = null, saas_app = null, same_site_cookie_attribute = null, scim_config = null, self_hosted_domains = null, service_auth_401_redirect = null, session_duration = null, skip_app_launcher_login_page = null, skip_interstitial = null, tags = null, target_criteria = null, type = "self_hosted" },
        { allow_authenticate_via_warp = null, allow_iframe = null, allowed_idps = null, app_launcher_logo_url = null, app_launcher_visible = null, aud = null, auto_redirect_to_identity = null, bg_color = null, cors_headers = null, custom_deny_message = null, custom_deny_url = null, custom_non_identity_deny_url = null, custom_pages = null, destinations = [{ cidr = null, hostname = null, l4_protocol = null, mcp_server_id = null, port_range = null, type = "public", uri = "clawrouter.arcforge.au/dashboard", vnet_id = null, worker_id = null }], domain = "clawrouter.arcforge.au/dashboard", enable_binding_cookie = null, footer_links = null, header_bg_color = null, http_only_cookie_attribute = null, id = "5a041ac0-421f-42cb-9051-800d1ac097b8", landing_page_design = null, logo_url = null, mfa_config = null, name = "ClawRouter Console", options_preflight_bypass = null, path_cookie_attribute = null, policies = [{ approval_groups = null, approval_required = null, connection_rules = null, created_at = null, decision = null, exclude = null, id = null, include = null, isolation_required = null, mfa_config = null, name = "staff", precedence = null, purpose_justification_prompt = null, purpose_justification_required = null, require = null, session_duration = null, updated_at = null }], read_service_tokens_from_header = null, saas_app = null, same_site_cookie_attribute = null, scim_config = null, self_hosted_domains = null, service_auth_401_redirect = null, session_duration = null, skip_app_launcher_login_page = null, skip_interstitial = null, tags = null, target_criteria = null, type = "self_hosted" },
        { allow_authenticate_via_warp = null, allow_iframe = null, allowed_idps = null, app_launcher_logo_url = null, app_launcher_visible = null, aud = null, auto_redirect_to_identity = null, bg_color = null, cors_headers = null, custom_deny_message = null, custom_deny_url = null, custom_non_identity_deny_url = null, custom_pages = null, destinations = [], domain = "other.arcforge.au", enable_binding_cookie = null, footer_links = null, header_bg_color = null, http_only_cookie_attribute = null, id = "app-other", landing_page_design = null, logo_url = null, mfa_config = null, name = "Another host", options_preflight_bypass = null, path_cookie_attribute = null, policies = [], read_service_tokens_from_header = null, saas_app = null, same_site_cookie_attribute = null, scim_config = null, self_hosted_domains = null, service_auth_401_redirect = null, session_duration = null, skip_app_launcher_login_page = null, skip_interstitial = null, tags = null, target_criteria = null, type = "self_hosted" },
      ]
    }
  }

  assert {
    condition     = length(local.unmanaged_apps) == 1 && local.unmanaged_apps[0].id == "app-old" && local.unmanaged_apps[0].policies == ["staff"]
    error_message = "The plan lists the hand-built app on the router's host, and not the adopted app (by ID)."
  }

  expect_failures = [check.no_hand_built_app_on_host]
}
