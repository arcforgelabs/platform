mock_provider "cloudflare" {}

variables {
  state_passphrase = "synthetic-example-only-for-local-test-000"
  adopt_console    = false
  samuel_email     = join("@", ["samuel", "arcforge.au"])
}

run "withdraw_preparation" {
  variables { prepare_workspace_console = false }
  command = plan
  assert {
    condition     = length(cloudflare_zero_trust_access_policy.workspace_console) == 0
    error_message = "Preparation requires explicit opt-in."
  }
}

run "staging_only" {
  command = plan
  assert {
    condition = (
      length(cloudflare_zero_trust_access_application.console.policies) == 2 &&
      one(cloudflare_zero_trust_access_application.console.allowed_idps) == var.clawrouter_staff_idp &&
      cloudflare_zero_trust_access_policy.gateway.decision == "non_identity" &&
      cloudflare_zero_trust_access_policy.samuel[0].session_duration == "15m" &&
      cloudflare_zero_trust_access_policy.workspace_console[0].decision == "allow" &&
      cloudflare_zero_trust_access_policy.workspace_console[0].session_duration == "15m" &&
      one(cloudflare_zero_trust_access_policy.workspace_console[0].include).email.email == var.samuel_email &&
      length(cloudflare_zero_trust_access_policy.workspace_console[0].require) == 3 &&
      one([for r in cloudflare_zero_trust_access_policy.workspace_console[0].require : r.device_posture.integration_uid if r.device_posture != null]) == "fd8aec6a-85c7-4729-9e64-507807710709" &&
      one([for r in cloudflare_zero_trust_access_policy.workspace_console[0].require : r.login_method.id if r.login_method != null]) == local.workspace_console_idp &&
      one([for r in cloudflare_zero_trust_access_policy.workspace_console[0].require : r.saml.attribute_name == "staff_username" && r.saml.attribute_value == "samuel" && r.saml.identity_provider_id == local.workspace_console_idp if r.saml != null]) &&
      one(cloudflare_zero_trust_access_policy.workspace_console[0].mfa_config.allowed_authenticators) == "security_key" &&
      !cloudflare_zero_trust_access_policy.workspace_console[0].mfa_config.mfa_disabled &&
      cloudflare_zero_trust_access_policy.workspace_console[0].mfa_config.session_duration == "0m"
    )
    error_message = "Preserve Staff, gateway, owner, provider, attribute and key restrictions."
  }
}

run "reject_other_account" {
  command = plan
  variables {
    prepare_workspace_console = true
    samuel_email              = "other@example.invalid"
  }
  plan_options { target = [cloudflare_zero_trust_access_policy.workspace_console] }
  expect_failures = [cloudflare_zero_trust_access_policy.workspace_console]
}

run "refuse_without_staff" {
  command = plan
  variables {
    prepare_workspace_console = true
    clawrouter_staff_idp      = null
  }
  plan_options { target = [cloudflare_zero_trust_access_policy.workspace_console] }
  expect_failures = [cloudflare_zero_trust_access_policy.workspace_console]
}

run "additive_console" {
  command = plan
  variables {
    prepare_workspace_console = true
    attach_workspace_console  = true
  }
  assert {
    condition = (
      toset(cloudflare_zero_trust_access_application.console.allowed_idps) == toset([var.clawrouter_staff_idp, local.workspace_console_idp]) &&
      length(cloudflare_zero_trust_access_application.console.policies) == 3 &&
      toset([for p in cloudflare_zero_trust_access_application.console.policies : p.precedence]) == toset([1, 2, 3]) &&
      one(cloudflare_zero_trust_access_application.workspace_status[0].allowed_idps) == local.workspace_console_idp &&
      one(cloudflare_zero_trust_access_application.workspace_status[0].destinations).uri == "clawrouter-staging.arcforge.au/workspace" &&
      length(cloudflare_zero_trust_access_application.workspace_status[0].policies) == 1
    )
    error_message = "Keep both old policies and restrict the new staging path to Workspace."
  }
}

run "no_attachment_before_preparation" {
  command = plan
  variables {
    prepare_workspace_console = false
    attach_workspace_console  = true
  }
  expect_failures = [cloudflare_zero_trust_access_application.console]
}
