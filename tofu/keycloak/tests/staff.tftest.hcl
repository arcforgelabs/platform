mock_provider "cloudflare" {}
mock_provider "keycloak" {
  mock_resource "keycloak_realm" { defaults = { id = "arcforge" } }
}
variables {
  application_user_profile_json = file("tests/fixtures/keycloak-26.8.1-user-profile.json")
  state_passphrase              = "synthetic-state-passphrase-0000000000000000"
  mail_token                    = "synthetic-mail-token"
  application_staff = {
    "staff@arcforge.au"   = { first_name = "Synthetic", last_name = "Staff", enabled = true }
    "revoked@arcforge.au" = { first_name = "Synthetic", last_name = "Revoked", enabled = false }
  }
}
run "email_ownership_and_staff_lifecycle" {
  command = plan
  assert {
    condition = alltrue([for name in ["email", "username"] :
      { for attr in keycloak_realm_user_profile.arcforge.attribute : attr.name => attr.permissions[0].edit }[name] == toset(["admin"])
    ])
    error_message = "Public account users must never edit the identity used for Access admission."
  }
  assert {
    condition = (keycloak_user.application_staff["staff@arcforge.au"].username == "staff@arcforge.au" &&
      !keycloak_user.application_staff["staff@arcforge.au"].email_verified &&
      length(keycloak_user.application_staff["staff@arcforge.au"].initial_password) == 0 &&
      contains(keycloak_user.application_staff["staff@arcforge.au"].required_actions, "VERIFY_EMAIL") &&
    !keycloak_user.application_staff["revoked@arcforge.au"].enabled)
    error_message = "Staff start unverified without an operator-known password; revocation disables the existing subject."
  }
}
run "group_namespaces_do_not_replace_the_legacy_contract" {
  command = plan
  assert {
    condition = (keycloak_openid_group_membership_protocol_mapper.group_paths.full_path &&
      keycloak_openid_group_membership_protocol_mapper.group_paths.claim_name == "group_paths" &&
      contains(keycloak_openid_client_default_scopes.cloudflare_access.default_scopes, "group_paths") &&
      contains(cloudflare_zero_trust_access_identity_provider.arcforge.config.claims, "group_paths") &&
    !keycloak_openid_group_membership_protocol_mapper.groups.full_path)
    error_message = "New group grants use full paths; do not break the existing flat claim in a staff repair."
  }
}
run "tier_zero_is_not_an_application_user" {
  command = plan
  variables {
    application_staff = {
      "identity@arcforge.au" = { first_name = "Synthetic", last_name = "Root", enabled = true }
    }
  }
  expect_failures = [var.application_staff]
}
run "customers_are_not_staff" {
  command = plan
  variables {
    application_staff = {
      "person@example.com" = { first_name = "Synthetic", last_name = "Customer", enabled = true }
    }
  }
  expect_failures = [var.application_staff]
}

run "missing_profile_adoption_fails_closed" {
  command = plan
  variables { application_user_profile_json = null }
  expect_failures = [var.application_user_profile_json]
}
run "unknown_attribute_fields_are_not_discarded" {
  command = plan
  variables {
    application_user_profile_json = jsonencode(merge(jsondecode(file("tests/fixtures/keycloak-26.8.1-user-profile.json")), {
      attributes = [for a in jsondecode(file("tests/fixtures/keycloak-26.8.1-user-profile.json")).attributes : merge(a, { futureSetting = true })]
    }))
  }
  expect_failures = [var.application_user_profile_json]
}
run "unknown_group_fields_are_not_discarded" {
  command = plan
  variables {
    application_user_profile_json = jsonencode(merge(jsondecode(file("tests/fixtures/keycloak-26.8.1-user-profile.json")), {
      groups = [{ name = "user-metadata", futureSetting = true }]
    }))
  }
  expect_failures = [var.application_user_profile_json]
}
run "unsupported_annotation_shapes_are_not_stringified" {
  command = plan
  variables {
    application_user_profile_json = jsonencode(merge(jsondecode(file("tests/fixtures/keycloak-26.8.1-user-profile.json")), {
      attributes = [for a in jsondecode(file("tests/fixtures/keycloak-26.8.1-user-profile.json")).attributes : merge(a, { annotations = { options = ["one", "two"] } })]
    }))
  }
  expect_failures = [var.application_user_profile_json]
}

run "signin_rules" {
  command = plan
  variables {
    clawrouter_admins = ["staff@arcforge.au", "revoked@arcforge.au"]
  }
  assert {
    condition     = keycloak_group_memberships.staff_signin.members == toset(["staff@arcforge.au"])
    error_message = "Every enabled staff member, and only they, gets the second-step floor."
  }
  assert {
    condition     = keycloak_group_memberships.clawrouter_admins.members == toset(["staff@arcforge.au"])
    error_message = "A revoked ClawRouter administrator keeps no security key rule membership."
  }
  assert {
    condition = (keycloak_authentication_execution.browser_key.requirement == "REQUIRED" &&
      keycloak_authentication_execution.browser_key.authenticator == "webauthn-authenticator" &&
      keycloak_authentication_execution.browser_rule_none_yet.requirement == "REQUIRED" &&
      keycloak_authentication_execution.browser_rule_none_yet.authenticator == "auth-otp-form" &&
      keycloak_authentication_execution_config.browser_key_condition.config.condUserRole == "signin-security-key" &&
    alltrue([for c in keycloak_authentication_execution_config.browser_second_step_not_rule : c.config.negate == "true"]))
    error_message = "The security key rule needs a key; the second-step rule makes a set-up; the optional step skips rule holders."
  }
  assert {
    condition = (contains(cloudflare_zero_trust_access_identity_provider.arcforge.config.claims, "amr") &&
      keycloak_generic_protocol_mapper.cloudflare_access_amr.protocol_mapper == "oidc-amr-mapper" &&
      keycloak_authentication_execution_config.amr["key"].config["default.reference.value"] == "hwk" &&
    alltrue([for c in keycloak_authentication_execution_config.amr : c.config["default.reference.maxAge"] == "36000"]))
    error_message = "Access gets amr; a security key step names hwk; every step keeps its name for the session."
  }
}

run "clawrouter_admins_are_staff" {
  command = plan
  variables {
    clawrouter_admins = ["person@example.com"]
  }
  expect_failures = [var.clawrouter_admins]
}
