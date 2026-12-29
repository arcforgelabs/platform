mock_provider "cloudflare" {}

variables {
  prepare_workspace_console = false
  state_passphrase          = "synthetic-example-only-for-local-test-000"
  adopt_console             = false
}

run "owner_only_policy" {
  command = plan
  variables {
    samuel_email = join("@", ["samuel", "arcforge.au"])
  }
  plan_options { target = [cloudflare_zero_trust_access_policy.samuel, cloudflare_zero_trust_access_policy.gateway] }
  assert {
    condition = (
      cloudflare_zero_trust_access_policy.samuel[0].decision == "allow" &&
      length(cloudflare_zero_trust_access_policy.samuel[0].include) == 1 &&
      one(cloudflare_zero_trust_access_policy.samuel[0].include).email.email == var.samuel_email &&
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
    samuel_email         = join("@", ["samuel", "arcforge.au"])
    clawrouter_staff_idp = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
  }
  assert {
    condition     = !local.staff_provider_matches
    error_message = "An unverified UUID must fail the provider check independently of email."
  }
  expect_failures = [cloudflare_zero_trust_access_policy.samuel]
}

run "right_username_wrong_domain" {
  command = plan
  variables { samuel_email = "samuel@example.org" }
  expect_failures = [cloudflare_zero_trust_access_policy.samuel]
  assert {
    condition     = !local.staff_email_matches
    error_message = "The correct username in another domain must fail."
  }
}
run "missing_email" {
  command         = plan
  expect_failures = [cloudflare_zero_trust_access_policy.samuel]
  assert {
    condition     = !local.staff_email_matches
    error_message = "An absent email must not authorise a login."
  }
}

run "verified_staff_console" {
  command = plan
  variables {
    samuel_email = join("@", ["samuel", "arcforge.au"])
  }
  assert {
    condition = (
      local.staff_provider_matches && local.staff_email_matches &&
      one(cloudflare_zero_trust_access_application.console.allowed_idps) == var.clawrouter_staff_idp &&
      length(cloudflare_zero_trust_access_application.console.policies) == 2 &&
      toset([for p in cloudflare_zero_trust_access_application.console.policies : p.precedence]) == toset([1, 2]) &&
      cloudflare_zero_trust_access_policy.samuel[0].session_duration == "15m" &&
      one(cloudflare_zero_trust_access_policy.samuel[0].include).email.email == var.samuel_email &&
      length(cloudflare_zero_trust_access_application.console.destinations) == 5 &&
      cloudflare_zero_trust_access_application.console.http_only_cookie_attribute &&
      !cloudflare_zero_trust_access_application.console.app_launcher_visible
    )
    error_message = "Only the approved Staff provider and the two ordered policies may protect the five Console paths."
  }
}

run "wrong_staff_name" {
  command = plan
  variables {
    samuel_email = join("@", ["wrong-user", "arcforge.au"])
  }
  expect_failures = [cloudflare_zero_trust_access_policy.samuel]
}


run "reject_other_console" {
  command = plan
  variables {
    samuel_email   = join("@", ["samuel", "arcforge.au"])
    console_app_id = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
  }
  expect_failures = [cloudflare_zero_trust_access_application.console]
}

run "empty_email" {
  command = plan
  variables { samuel_email = "" }
  expect_failures = [cloudflare_zero_trust_access_policy.samuel]
}

run "trailing_space" {
  command = plan
  variables { samuel_email = join("@", ["samuel", "arcforge.au "]) }
  expect_failures = [cloudflare_zero_trust_access_policy.samuel]
}
