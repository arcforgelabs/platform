mock_provider "cloudflare" {}

variables {
  state_passphrase = "synthetic-example-only-for-local-test-000"
  adopt_console    = false
}

run "owner_only_policy" {
  command = plan
  variables {
    clawrouter_staff_email = "operator@example.com"
    clawrouter_staff_idp   = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
  }
  plan_options { target = [cloudflare_zero_trust_access_policy.samuel, cloudflare_zero_trust_access_policy.gateway] }
  assert {
    condition = (
      cloudflare_zero_trust_access_policy.samuel[0].decision == "allow" &&
      length(cloudflare_zero_trust_access_policy.samuel[0].include) == 1 &&
      one(cloudflare_zero_trust_access_policy.samuel[0].include).email.email == "operator@example.com" &&
      length(cloudflare_zero_trust_access_policy.samuel[0].require) == 2 &&
      one([for r in cloudflare_zero_trust_access_policy.samuel[0].require : r.login_method.id if r.login_method != null]) == var.clawrouter_staff_idp &&
      one([for r in cloudflare_zero_trust_access_policy.samuel[0].require : r.saml.attribute_name == "staff_username" && r.saml.attribute_value == "samuel" && r.saml.identity_provider_id == var.clawrouter_staff_idp if r.saml != null]) &&
      cloudflare_zero_trust_access_policy.gateway.decision == "non_identity"
    )
    error_message = "Only the named Staff login and the existing gateway may enter."
  }
}

run "reject_invalid_id" {
  command = plan
  variables {
    clawrouter_staff_idp = "invalid"
  }
  expect_failures = [var.clawrouter_staff_idp]
}
run "reject_unverified_provider" {
  command = plan
  variables {
    clawrouter_staff_email = "operator@example.com"
    clawrouter_staff_idp   = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
  }
  expect_failures = [cloudflare_zero_trust_access_application.console]
}
