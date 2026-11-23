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
    condition = alltrue([for attr in keycloak_realm_user_profile.arcforge.attribute :
      length(attr.required_for_roles) == 0 && length(attr.required_for_scopes) == 0
      if contains(["firstName", "lastName"], attr.name)
    ])
    error_message = "Sign-up asks for the email only: first and last name are never required."
  }
  assert {
    condition     = { for attr in keycloak_realm_user_profile.arcforge.attribute : attr.name => attr.required_for_roles }["email"] == toset(["user"])
    error_message = "The email stays required."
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

run "staff_step_up" {
  command = plan
  assert {
    condition = (keycloak_generic_protocol_mapper.step_up_auth_time.client_id == keycloak_openid_client.cloudflare_access_step_up.id &&
      keycloak_generic_protocol_mapper.step_up_auth_time.protocol_mapper == "oidc-usersessionmodel-note-mapper" &&
      keycloak_generic_protocol_mapper.step_up_auth_time.config["user.session.note"] == "AUTH_TIME" &&
      keycloak_generic_protocol_mapper.step_up_auth_time.config["claim.name"] == "keycloak_auth_time" &&
      keycloak_generic_protocol_mapper.step_up_auth_time.config["jsonType.label"] == "String" &&
      keycloak_generic_protocol_mapper.step_up_auth_time.config["userinfo.token.claim"] == "true" &&
      keycloak_generic_protocol_mapper.step_up_auth_time.config["id.token.claim"] == "true" &&
      keycloak_generic_protocol_mapper.step_up_auth_time.config["access.token.claim"] == "true" &&
      keycloak_generic_protocol_mapper.step_up_auth_time.config["introspection.token.claim"] == "false" &&
      contains(keycloak_openid_client_default_scopes.cloudflare_access_step_up.default_scopes, "basic") &&
    contains(cloudflare_zero_trust_access_identity_provider.arcforge_step_up.config.claims, "keycloak_auth_time"))
    error_message = "Access must receive the real login time from the staff client, including UserInfo."
  }
  assert {
    condition = (keycloak_authentication_execution.step_up_password.authenticator == "auth-username-password-form" &&
      keycloak_authentication_execution.step_up_password.requirement == "REQUIRED" &&
      keycloak_authentication_execution.step_up_key.authenticator == "webauthn-authenticator" &&
      keycloak_authentication_execution.step_up_key.requirement == "REQUIRED" &&
      keycloak_authentication_execution.step_up_key.parent_flow_alias == keycloak_authentication_subflow.step_up_key.alias &&
      keycloak_authentication_subflow.step_up_key.requirement == "CONDITIONAL" &&
      keycloak_authentication_execution.step_up_key_condition.authenticator == "conditional-user-configured" &&
    keycloak_authentication_execution_config.step_up_amr["key"].config["default.reference.value"] == "hwk")
    error_message = "The step-up flow asks for the password and an existing security key every time, with no cookie step and no key registration, and names the key hwk."
  }
  assert {
    condition = (keycloak_openid_client.cloudflare_access_step_up.client_id == "cloudflare-access-step-up" &&
      !keycloak_openid_client.cloudflare_access_step_up.direct_access_grants_enabled &&
      cloudflare_zero_trust_access_identity_provider.arcforge_step_up.name == "Arc Forge step-up" &&
    contains(cloudflare_zero_trust_access_identity_provider.arcforge_step_up.config.claims, "amr"))
    error_message = "Access signs staff in for a step-up through its own client and login method, with amr."
  }
}
