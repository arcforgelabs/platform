mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
  }
  # Same-name connections exercise the actual root fail-closed guard.
  # Full nullable objects prevent randomized mock values in nested config.
  mock_data "cloudflare_zero_trust_access_identity_providers" {
    defaults = {
      result = [
        { id = "idp-arcforge", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/auth", authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/certs", claims = null, client_id = "cloudflare-access", client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = "email", enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = true, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = ["openid", "email", "profile"], sign_request = null, sso_target_url = null, support_groups = null, token_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/token", use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-wrong-issuer", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = "https://attacker.example/realms/arcforge/protocol/openid-connect/auth", authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = "https://attacker.example/realms/arcforge/protocol/openid-connect/certs", claims = null, client_id = "cloudflare-access", client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = "email", enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = true, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = ["openid", "email", "profile"], sign_request = null, sso_target_url = null, support_groups = null, token_url = "https://attacker.example/realms/arcforge/protocol/openid-connect/token", use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-private-issuer", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = "https://staff.tailnet.example/realms/staff/protocol/openid-connect/auth", authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = "https://staff.tailnet.example/realms/staff/protocol/openid-connect/certs", claims = null, client_id = "cloudflare-access", client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = "email", enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = true, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = ["openid", "email", "profile"], sign_request = null, sso_target_url = null, support_groups = null, token_url = "https://staff.tailnet.example/realms/staff/protocol/openid-connect/token", use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-wrong-token", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/auth", authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/certs", claims = null, client_id = "cloudflare-access", client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = "email", enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = true, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = ["openid", "email", "profile"], sign_request = null, sso_target_url = null, support_groups = null, token_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/wrong-token", use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-wrong-certs", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/auth", authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/wrong-certs", claims = null, client_id = "cloudflare-access", client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = "email", enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = true, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = ["openid", "email", "profile"], sign_request = null, sso_target_url = null, support_groups = null, token_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/token", use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-wrong-client", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/auth", authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/certs", claims = null, client_id = "other-client", client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = "email", enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = true, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = ["openid", "email", "profile"], sign_request = null, sso_target_url = null, support_groups = null, token_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/token", use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-no-pkce", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/auth", authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/certs", claims = null, client_id = "cloudflare-access", client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = "email", enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = false, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = ["openid", "email", "profile"], sign_request = null, sso_target_url = null, support_groups = null, token_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/token", use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-wrong-email", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/auth", authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/certs", claims = null, client_id = "cloudflare-access", client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = "preferred_username", enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = true, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = ["openid", "email", "profile"], sign_request = null, sso_target_url = null, support_groups = null, token_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/token", use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-no-email-scope", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/auth", authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/certs", claims = null, client_id = "cloudflare-access", client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = "email", enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = true, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = ["openid", "profile"], sign_request = null, sso_target_url = null, support_groups = null, token_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/token", use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-saml", type = "saml", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/auth", authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/certs", claims = null, client_id = "cloudflare-access", client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = "email", enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = true, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = ["openid", "email", "profile"], sign_request = null, sso_target_url = null, support_groups = null, token_url = "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/token", use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-otp", type = "onetimepin", name = "One-time PIN", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
      ]
    }
  }
  mock_resource "cloudflare_zero_trust_tunnel_cloudflared" {
    defaults = { id = "11111111-2222-3333-4444-555555555555" }
  }
  mock_resource "cloudflare_zero_trust_access_application" {
    defaults = { aud = "aud-tag-for-test" }
  }
}

mock_provider "linode" {
  mock_resource "linode_firewall" {
    defaults = { id = "212351051" }
  }
}
mock_provider "tailscale" {}
variables {
  staff_identity_provider_id = "idp-arcforge"
  staff                      = { emails = ["operator@arcforge.au", "member@arcforge.au"] }
  support_email              = "operator@arcforge.au"
  state_passphrase           = "synthetic-maintenance-passphrase-000000"
  linode_token               = "synthetic"
  gateway_ssh_public_key     = "ssh-ed25519 AAAATEST gateway"
}
run "separate_internal_host" {
  command = plan
  assert {
    condition     = module.host.hostname == "prod-arc-maint-01"
    error_message = "The bootstrap stack must create the maintenance host, never Haven."
  }
}

run "customer_otp_is_refused" {
  command = plan
  variables {
    staff_identity_provider_id = "idp-otp"
  }
  expect_failures = [cloudflare_zero_trust_access_group.support]
}
run "unknown_staff_identity_is_refused" {
  command = plan
  variables {
    staff_identity_provider_id = "idp-missing"
  }
  expect_failures = [cloudflare_zero_trust_access_group.support]
}
run "wrong_issuer_is_refused" {
  command = plan
  variables {
    staff_identity_provider_id = "idp-wrong-issuer"
  }
  expect_failures = [cloudflare_zero_trust_access_group.support]
}

run "private_issuer_is_refused" {
  command = plan
  variables {
    staff_identity_provider_id = "idp-private-issuer"
  }
  expect_failures = [cloudflare_zero_trust_access_group.support]
}

run "wrong_token_is_refused" {
  command = plan
  variables {
    staff_identity_provider_id = "idp-wrong-token"
  }
  expect_failures = [cloudflare_zero_trust_access_group.support]
}

run "wrong_certs_is_refused" {
  command = plan
  variables {
    staff_identity_provider_id = "idp-wrong-certs"
  }
  expect_failures = [cloudflare_zero_trust_access_group.support]
}

run "wrong_client_is_refused" {
  command = plan
  variables {
    staff_identity_provider_id = "idp-wrong-client"
  }
  expect_failures = [cloudflare_zero_trust_access_group.support]
}

run "no_pkce_is_refused" {
  command = plan
  variables {
    staff_identity_provider_id = "idp-no-pkce"
  }
  expect_failures = [cloudflare_zero_trust_access_group.support]
}

run "wrong_email_is_refused" {
  command = plan
  variables {
    staff_identity_provider_id = "idp-wrong-email"
  }
  expect_failures = [cloudflare_zero_trust_access_group.support]
}

run "no_email_scope_is_refused" {
  command = plan
  variables {
    staff_identity_provider_id = "idp-no-email-scope"
  }
  expect_failures = [cloudflare_zero_trust_access_group.support]
}

run "saml_is_refused" {
  command = plan
  variables {
    staff_identity_provider_id = "idp-saml"
  }
  expect_failures = [cloudflare_zero_trust_access_group.support]
}

run "nonstaff_support_is_refused" {
  command = plan
  variables {
    support_email = "outsider@staff.example"
  }
  expect_failures = [var.support_email]
}
run "empty_staff_is_refused" {
  command = plan
  variables {
    staff = { emails = [] }
  }
  expect_failures = [var.staff]
}
run "shared_widget_origin_is_refused" {
  command = plan
  variables {
    widget_hostname = "aegis.arcforge.au"
  }
  expect_failures = [var.widget_hostname]
}

run "guests_are_disabled_on_maintenance" {
  command = plan
  variables {
    staff = { emails = ["operator@arcforge.au", "guest@example.com"] }
  }
  expect_failures = [var.staff]
}
run "tier_zero_cannot_enter_daily_maintenance_app" {
  command = plan
  variables {
    staff = { emails = ["operator@arcforge.au", "identity@arcforge.au"] }
  }
  expect_failures = [var.staff]
}

run "wildcard_is_not_an_individual_staff_identity" {
  command = plan
  variables {
    staff = { emails = ["operator@arcforge.au", "*@arcforge.au"] }
  }
  expect_failures = [var.staff]
}

run "account_access_admits_the_arc_forge_account" {
  command = plan
  variables { account_access = true }

  assert {
    condition     = length(output.gateway_config.staff.emails) == 0 && output.gateway_config.box.account == one(regexall("(?m)^ *internal_account_id *= *\"(c[0-9a-hjkmnp-tv-z]{5})\" *$", file("../keycloak/internal.tf")))[0] && output.gateway_config.box.id == "bhkbde"
    error_message = "The run reads the user list from the box's Keycloak groups, not from this stack."
  }
}

run "explicit_staff_list_by_default" {
  command = plan

  assert {
    condition     = !contains(keys(output.gateway_config), "box") && output.gateway_config.staff.emails == tolist(["operator@arcforge.au", "member@arcforge.au"])
    error_message = "Off by default: the explicit staff list, with no box."
  }
}
