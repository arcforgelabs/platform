# Plans the stack against fake providers: no credential, no network. Run
# from tofu/customers:
#   tofu init -backend=false && tofu test
# It proves what a customer file turns into, not that the providers accept it.

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
  }
  mock_data "cloudflare_zero_trust_access_identity_providers" {
    defaults = {
      result = [
        { id = "idp-google", type = "google", name = "Google", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-otp", type = "onetimepin", name = "One-time PIN", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
      ]
    }
  }
  mock_data "cloudflare_account_api_token_permission_groups_list" {
    defaults = { result = [{ id = "pg-r2-write", name = "Workers R2 Storage Bucket Item Write", category = "R2", is_selectable = true, scopes = ["com.cloudflare.edge.r2.bucket"] }] }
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
  state_passphrase        = "test-passphrase-that-is-long-enough-000"
  linode_token            = "test"
  tailscale_oauth_client  = "tskey-client-kTEST-notreal"
  operator_ssh_public_key = "ssh-ed25519 AAAATEST operator"
  customers_dir           = "tests/fixtures/one"
}

run "two_customers" {
  command = plan

  assert {
    condition     = toset(keys(module.gateway)) == toset(["cacme0", "czed00"])
    error_message = "One Gateway per customer file."
  }

  # Access
  assert {
    condition     = module.gateway["cacme0"].hostname == "cacme0.arcforge.space" && module.gateway["cacme0"].widget_hostname == "cacme0-widgets.arcforge.space"
    error_message = "Host names."
  }
  assert {
    condition     = cloudflare_zero_trust_access_group.support.name == "Arc Forge support" && length(cloudflare_zero_trust_access_group.support.include) == 1
    error_message = "One shared support group, with the support address once."
  }

  # Host
  assert {
    condition     = module.gateway["czed00"].host == "prod-gw-czed00-01" && module.gateway["cacme0"].host == "prod-gw-cacme0-02"
    error_message = "Host label <env>-<role>-<client id>-<instance> (platform#514)."
  }
}

run "access_app_and_tunnel" {
  command = plan

  module {
    source = "../modules/customer-gateway"
  }

  variables {
    client_id                    = "cacme0"
    login                        = "email_code"
    staff_emails                 = ["ann@acme.example"]
    agent_name                   = "Acme"
    support_group_id             = "grp-support"
    account_id                   = "acct0000000000000000000000000000"
    zone_id                      = "zone0000000000000000000000000000"
    zone_name                    = "arcforge.space"
    team_name                    = "steep-queen-0096"
    identity_provider_id         = "idp-otp"
    r2_write_permission_group_id = "pg-r2-write"
  }

  assert {
    condition = (
      cloudflare_zero_trust_access_application.gateway.type == "self_hosted" &&
      cloudflare_zero_trust_access_application.gateway.allowed_idps == toset(["idp-otp"]) &&
      cloudflare_zero_trust_access_application.gateway.auto_redirect_to_identity == true &&
      cloudflare_zero_trust_access_application.gateway.app_launcher_visible == false &&
      cloudflare_zero_trust_access_application.gateway.http_only_cookie_attribute == true
    )
    error_message = "Access app: one login method, instant authentication, launcher hidden, HttpOnly cookies."
  }
  assert {
    condition     = cloudflare_zero_trust_access_policy.staff.session_duration == "24h" && cloudflare_zero_trust_access_policy.support.session_duration == "8h"
    error_message = "Staff 24 h, support 8 h."
  }
  assert {
    condition     = cloudflare_zero_trust_tunnel_cloudflared.gateway.name == "cacme0-gw" && cloudflare_zero_trust_tunnel_cloudflared.gateway.config_src == "cloudflare"
    error_message = "Remotely managed tunnel <client id>-gw."
  }
  assert {
    condition = (
      length(cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress) == 3 &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[0].service == "http://localhost:18789" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[0].origin_request.access.required == true &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[0].origin_request.access.team_name == "steep-queen-0096" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[1].service == "http://localhost:18790" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[1].origin_request == null &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[2].service == "http_status:404"
    )
    error_message = "Ingress: Access-checked Gateway, widgets with no Access, 404 catch-all."
  }
  assert {
    condition     = alltrue([for r in cloudflare_dns_record.gateway : r.proxied && r.type == "CNAME"])
    error_message = "Two proxied CNAMEs."
  }
  assert {
    condition     = cloudflare_r2_bucket.backups.name == "cacme0-gw-backups" && cloudflare_r2_bucket.backups.location == "oc"
    error_message = "Private bucket in Oceania."
  }
  assert {
    condition = (
      tailscale_tailnet_key.join.reusable == false &&
      tailscale_tailnet_key.join.preauthorized == true &&
      tailscale_tailnet_key.join.tags == toset(["tag:customer"])
    )
    error_message = "Single-use, pre-approved tag:customer key."
  }
  assert {
    condition = (
      linode_instance.gateway.type == "g6-standard-2" &&
      linode_instance.gateway.region == "ap-southeast" &&
      linode_instance.gateway.image == "linode/ubuntu26.04" &&
      linode_instance.gateway.backups_enabled == true &&
      linode_instance.gateway.tags == toset(["customer", "env:prod", "role:gw", "client:cacme0"]) &&
      linode_instance.gateway.root_pass == null &&
      length(linode_instance.gateway.authorized_keys) == 1
    )
    error_message = "Linode: size, region, image, backups, tag, operator key only, no stored root password."
  }
  assert {
    condition     = linode_firewall.gateway.inbound_policy == "DROP" && linode_firewall.gateway.outbound_policy == "ACCEPT"
    error_message = "Firewall drops all inbound."
  }
}

run "empty_staff_is_refused" {
  command = plan

  module {
    source = "../modules/customer-gateway"
  }

  variables {
    client_id                    = "cacme0"
    login                        = "email_code"
    agent_name                   = "Acme"
    support_group_id             = "grp-support"
    account_id                   = "acct0000000000000000000000000000"
    zone_id                      = "zone0000000000000000000000000000"
    zone_name                    = "arcforge.space"
    team_name                    = "steep-queen-0096"
    identity_provider_id         = "idp-otp"
    r2_write_permission_group_id = "pg-r2-write"
  }

  expect_failures = [cloudflare_zero_trust_access_group.staff]
}

run "login_not_built_yet_is_refused" {
  command = plan

  module {
    source = "../modules/customer-gateway"
  }

  variables {
    client_id                    = "cacme0"
    login                        = "google"
    staff_emails                 = ["ann@acme.example"]
    agent_name                   = "Acme"
    support_group_id             = "grp-support"
    account_id                   = "acct0000000000000000000000000000"
    zone_id                      = "zone0000000000000000000000000000"
    zone_name                    = "arcforge.space"
    team_name                    = "steep-queen-0096"
    identity_provider_id         = "idp-google"
    r2_write_permission_group_id = "pg-r2-write"
  }

  expect_failures = [var.login]
}

run "file_name_must_match" {
  command = plan

  variables {
    customers_dir = "tests/fixtures/bad-name"
  }

  expect_failures = [check.file_names]
}

run "arcforge_login_is_accepted" {
  command = plan

  module {
    source = "../modules/customer-gateway"
  }

  variables {
    client_id                    = "cacme0"
    login                        = "arcforge"
    staff_emails                 = ["ann@acme.example"]
    agent_name                   = "Acme"
    support_group_id             = "grp-support"
    account_id                   = "acct0000000000000000000000000000"
    zone_id                      = "zone0000000000000000000000000000"
    zone_name                    = "arcforge.space"
    team_name                    = "steep-queen-0096"
    identity_provider_id         = "idp-arcforge"
    r2_write_permission_group_id = "pg-r2-write"
  }

  assert {
    condition     = cloudflare_zero_trust_access_application.gateway.allowed_idps == toset(["idp-arcforge"])
    error_message = "An arcforge customer signs in only through the Arc Forge sign-in."
  }
}

run "client_name_as_id_is_refused" {
  command = plan

  module {
    source = "../modules/customer-gateway"
  }

  variables {
    client_id                    = "horizon"
    login                        = "email_code"
    staff_emails                 = ["ann@acme.example"]
    agent_name                   = "Acme"
    support_group_id             = "grp-support"
    account_id                   = "acct0000000000000000000000000000"
    zone_id                      = "zone0000000000000000000000000000"
    zone_name                    = "arcforge.space"
    team_name                    = "steep-queen-0096"
    identity_provider_id         = "idp-otp"
    r2_write_permission_group_id = "pg-r2-write"
  }

  expect_failures = [var.client_id]
}

run "display_name_is_required" {
  command = plan

  variables {
    customers_dir = "tests/fixtures/no-display-name"
  }

  expect_failures = [check.file_names]
}
