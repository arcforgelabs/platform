mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
  }
  mock_data "cloudflare_zero_trust_access_identity_providers" {
    defaults = {
      result = [
        { id = "idp-staff-keycloak", type = "oidc", name = "Staff Keycloak", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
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
  staff_identity_provider_id = "idp-staff-keycloak"
  staff                      = { emails = ["operator@staff.example"] }
  support_email              = "operator@staff.example"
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
