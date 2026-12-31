mock_provider "keycloak" {}
# Limit mock operations to this client. The mock provider cannot import
# existing realm resources from the unrelated master admin configuration.
variables {
  state_passphrase = "synthetic-state-passphrase-0000000000000000"
}

run "shared_request_only" {
  command = apply
  # Exercise the actual private stack setting without a test override.
  plan_options {
    target = [
      keycloak_openid_client.support_deep,
      keycloak_role.support_deep,
      keycloak_user_roles.support_deep,
      keycloak_openid_client_default_scopes.support_deep,
      keycloak_openid_client_optional_scopes.support_deep,
      keycloak_openid_audience_protocol_mapper.support_deep,
      keycloak_openid_user_client_role_protocol_mapper.support_deep,
      keycloak_generic_role_mapper.support_deep,
    ]
  }
  assert {
    condition = (
      one(keys(keycloak_openid_client.support_deep)) == "request" &&
      keycloak_openid_client.support_deep["request"].client_id == "staff-support-deep-request" &&
      !keycloak_openid_client.support_deep["request"].full_scope_allowed &&
      !keycloak_openid_client.support_deep["request"].use_refresh_tokens &&
      one(keycloak_openid_client_default_scopes.support_deep["request"].default_scopes) == "basic" &&
      length(keycloak_openid_client_optional_scopes.support_deep["request"].optional_scopes) == 0 &&
      !keycloak_user_roles.support_deep["request"].exhaustive &&
      keycloak_user_roles.support_deep["request"].user_id == keycloak_user.staff["samuel"].id &&
      one(keycloak_user_roles.support_deep["request"].role_ids) == keycloak_role.support_deep["request"].id &&
      keycloak_role.support_deep["request"].client_id == keycloak_openid_client.support_deep["request"].id &&
      keycloak_openid_user_client_role_protocol_mapper.support_deep["request"].client_id_for_role_mappings == "staff-support-deep-request" &&
      keycloak_openid_audience_protocol_mapper.support_deep["request"].included_custom_audience == "staff-support-deep-request"
    )
    error_message = "Use a single request audience with no customer identifier."
  }
}

run "disable_request_client" {
  variables { support_request_client_enabled = false }
  command = apply
  plan_options {
    target = [
      keycloak_openid_client.support_deep,
      keycloak_role.support_deep,
      keycloak_user_roles.support_deep,
      keycloak_openid_client_default_scopes.support_deep,
      keycloak_openid_client_optional_scopes.support_deep,
      keycloak_openid_audience_protocol_mapper.support_deep,
      keycloak_openid_user_client_role_protocol_mapper.support_deep,
      keycloak_generic_role_mapper.support_deep,
    ]
  }
  assert {
    condition = (
      length(keycloak_openid_client.support_deep) == 0 &&
      length(keycloak_role.support_deep) == 0 &&
      length(keycloak_user_roles.support_deep) == 0 &&
      length(keycloak_openid_client_default_scopes.support_deep) == 0 &&
      length(keycloak_openid_client_optional_scopes.support_deep) == 0 &&
      length(keycloak_openid_audience_protocol_mapper.support_deep) == 0 &&
      length(keycloak_openid_user_client_role_protocol_mapper.support_deep) == 0 &&
      length(keycloak_generic_role_mapper.support_deep) == 0
    )
    error_message = "Disabling request eligibility must leave no support client or assignment."
  }
}

run "one_person_one_client" {
  command = apply
  variables {
    support_request_client_enabled = false
    support_deep_identity_enabled  = true
  }
  plan_options {
    target = [
      keycloak_openid_client.support_deep,
      keycloak_role.support_deep,
      keycloak_user_roles.support_deep,
      keycloak_openid_client_default_scopes.support_deep,
      keycloak_openid_client_optional_scopes.support_deep,
      keycloak_openid_audience_protocol_mapper.support_deep,
      keycloak_openid_user_client_role_protocol_mapper.support_deep,
      keycloak_generic_role_mapper.support_deep,
    ]
  }
  assert {
    condition = (
      one(keys(keycloak_openid_client.support_deep)) == "brtnrg" &&
      keycloak_openid_client.support_deep["brtnrg"].client_id == "staff-support-deep-brtnrg" &&
      !keycloak_openid_client.support_deep["brtnrg"].full_scope_allowed &&
      !keycloak_openid_client.support_deep["brtnrg"].use_refresh_tokens &&
      !keycloak_openid_client.support_deep["brtnrg"].standard_flow_enabled &&
      !keycloak_openid_client.support_deep["brtnrg"].implicit_flow_enabled &&
      !keycloak_openid_client.support_deep["brtnrg"].direct_access_grants_enabled &&
      !keycloak_openid_client.support_deep["brtnrg"].service_accounts_enabled &&
      keycloak_openid_client.support_deep["brtnrg"].oauth2_device_authorization_grant_enabled &&
      keycloak_openid_client.support_deep["brtnrg"].access_token_lifespan == "300" &&
      one(keycloak_openid_client.support_deep["brtnrg"].authentication_flow_binding_overrides).browser_id == keycloak_authentication_flow.openbao_browser.id &&
      keycloak_authentication_execution.openbao_passkey.requirement == "REQUIRED" &&
      keycloak_authentication_execution.openbao_passkey.authenticator == "webauthn-authenticator-passwordless"
    )
    error_message = "Only the attended Staff device flow is supported."
  }
  assert {
    condition = (
      keycloak_role.support_deep["brtnrg"].client_id == keycloak_openid_client.support_deep["brtnrg"].id &&
      keycloak_role.support_deep["brtnrg"].name == "support-deep" &&
      keycloak_user_roles.support_deep["brtnrg"].user_id == keycloak_user.staff["samuel"].id &&
      !keycloak_user_roles.support_deep["brtnrg"].exhaustive &&
      one(keycloak_user_roles.support_deep["brtnrg"].role_ids) == keycloak_role.support_deep["brtnrg"].id &&
      keycloak_generic_role_mapper.support_deep["brtnrg"].role_id == keycloak_role.support_deep["brtnrg"].id &&
      one(keycloak_openid_client_default_scopes.support_deep["brtnrg"].default_scopes) == "basic" &&
      length(keycloak_openid_client_optional_scopes.support_deep["brtnrg"].optional_scopes) == 0 &&
      keycloak_openid_user_client_role_protocol_mapper.support_deep["brtnrg"].client_id_for_role_mappings == "staff-support-deep-brtnrg" &&
      keycloak_openid_audience_protocol_mapper.support_deep["brtnrg"].included_custom_audience == "staff-support-deep-brtnrg"
    )
    error_message = "Only one additive client role may be assigned to the named Staff account."
  }
}


run "reject_parallel_clients" {
  command = plan
  variables {
    support_request_client_enabled = true
    support_deep_identity_enabled  = true
  }
  plan_options { target = [keycloak_openid_client.support_deep] }
  expect_failures = [keycloak_openid_client.support_deep]
}
