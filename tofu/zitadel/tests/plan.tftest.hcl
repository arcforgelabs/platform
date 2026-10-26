# Plans the stack against fake providers: no credential, no network. Run
# from tofu/zitadel:
#   tofu init -backend=false && tofu test
# It proves what the stack asks for, not that Zitadel accepts it.

mock_provider "cloudflare" {}

mock_provider "zitadel" {
  mock_resource "zitadel_org" {
    defaults = { id = "300000000000000001" }
  }
  mock_resource "zitadel_project" {
    defaults = { id = "300000000000000002" }
  }
  mock_resource "zitadel_action" {
    defaults = { id = "300000000000000004" }
  }
  mock_resource "zitadel_application_oidc" {
    defaults = { client_id = "300000000000000003", client_secret = "fake-secret" }
  }
}

variables {
  state_passphrase = "test-passphrase-that-is-long-enough-000"
  zitadel_domain   = "arcforge-test.zitadel.cloud"
  zitadel_key_json = "{}"
}

run "nobody_registers_and_mfa_is_forced" {
  command = plan

  assert {
    condition     = zitadel_default_login_policy.default.allow_register == false
    error_message = "Accounts start from zero: nobody may register themselves."
  }

  assert {
    condition     = zitadel_default_login_policy.default.force_mfa && !zitadel_default_login_policy.default.force_mfa_local_only && zitadel_default_login_policy.default.mfa_init_skip_lifetime == "0s"
    error_message = "Every sign-in needs a second factor or a passkey, and setup cannot be skipped."
  }

  assert {
    condition     = zitadel_project.claws.project_role_check && zitadel_project.claws.has_project_check
    error_message = "A person with no role, or an organisation with no grant, cannot sign in."
  }
}

run "access_signs_in_through_zitadel" {
  command = plan

  assert {
    condition     = zitadel_application_oidc.cloudflare_access.redirect_uris == tolist(["https://steep-queen-0096.cloudflareaccess.com/cdn-cgi/access/callback"])
    error_message = "The Access app returns only to our Zero Trust team's callback."
  }

  assert {
    condition     = cloudflare_zero_trust_access_identity_provider.zitadel.type == "oidc" && cloudflare_zero_trust_access_identity_provider.zitadel.config.auth_url == "https://arcforge-test.zitadel.cloud/oauth/v2/authorize" && cloudflare_zero_trust_access_identity_provider.zitadel.config.pkce_enabled
    error_message = "Access uses the instance's own OpenID endpoints with PKCE."
  }

  assert {
    condition     = contains(cloudflare_zero_trust_access_identity_provider.zitadel.config.claims, "groups") && zitadel_application_oidc.cloudflare_access.id_token_userinfo_assertion
    error_message = "Access gets the email (user info in the ID token) and the flat groups claim."
  }

  assert {
    condition     = zitadel_action.groups_claim.name == "groupsClaim" && length(zitadel_trigger_actions.groups_claim) == 2 && !zitadel_action.groups_claim.allowed_to_fail
    error_message = "The groups action runs before the user info and the access token, and a failure stops the sign-in."
  }

  assert {
    condition     = length(zitadel_application_oidc.portal) == 0
    error_message = "No portal app until the portal has an address."
  }
}

run "portal_app_when_it_has_an_address" {
  command = plan

  variables {
    portal_hostname = "console.arcforge.au"
  }

  assert {
    condition     = zitadel_application_oidc.portal[0].redirect_uris == tolist(["https://console.arcforge.au/auth/callback"]) && zitadel_default_login_policy.default.default_redirect_uri == "https://console.arcforge.au/"
    error_message = "The portal app returns only to the portal's callback."
  }
}

run "domain_is_a_host_name" {
  command = plan

  variables {
    zitadel_domain = "https://arcforge-test.zitadel.cloud/"
  }

  expect_failures = [var.zitadel_domain]
}
