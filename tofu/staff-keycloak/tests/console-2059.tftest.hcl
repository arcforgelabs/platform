mock_provider "keycloak" {}
variables {
  state_passphrase = "synthetic-state-passphrase-0000000000000000"
}

run "absent_by_default" {
  command = apply
  plan_options {
    target = [
      keycloak_openid_client.console_2059,
      keycloak_openid_client_default_scopes.console_2059,
      keycloak_openid_audience_protocol_mapper.console_2059,
      keycloak_openid_hardcoded_claim_protocol_mapper.console_2059,
      keycloak_openid_client_optional_scopes.console_2059,
    ]
  }
  assert {
    condition = (
      length(keycloak_openid_client.console_2059) == 0 &&
      length(keycloak_openid_client_default_scopes.console_2059) == 0 &&
      length(keycloak_openid_audience_protocol_mapper.console_2059) == 0 &&
      length(keycloak_openid_hardcoded_claim_protocol_mapper.console_2059) == 0 &&
      length(keycloak_openid_client_optional_scopes.console_2059) == 0
    )
    error_message = "Check exact release and temporary Staff resources."
  }
}

run "enable_exact_cut" {
  command = apply
  variables { console_2059_approval_enabled = true }
  plan_options {
    target = [
      keycloak_openid_client.console_2059,
      keycloak_openid_client_default_scopes.console_2059,
      keycloak_openid_audience_protocol_mapper.console_2059,
      keycloak_openid_hardcoded_claim_protocol_mapper.console_2059,
      keycloak_openid_client_optional_scopes.console_2059,
    ]
  }
  assert {
    condition = (
      length(keycloak_openid_client.console_2059) == 1 &&
      length(keycloak_openid_client_default_scopes.console_2059) == 1 &&
      length(keycloak_openid_audience_protocol_mapper.console_2059) == 1 &&
      length(keycloak_openid_hardcoded_claim_protocol_mapper.console_2059) == 5 &&
      length(keycloak_openid_client_optional_scopes.console_2059) == 1 &&
      keycloak_openid_client.console_2059[0].client_id == "openbao-console-2059" &&
      keycloak_openid_client.console_2059[0].enabled &&
      keycloak_openid_client.console_2059[0].oauth2_device_authorization_grant_enabled &&
      !keycloak_openid_client.console_2059[0].full_scope_allowed &&
      !keycloak_openid_client.console_2059[0].use_refresh_tokens &&
      !keycloak_openid_client.console_2059[0].service_accounts_enabled &&
      !keycloak_openid_client.console_2059[0].implicit_flow_enabled &&
      !keycloak_openid_client.console_2059[0].standard_flow_enabled &&
      !keycloak_openid_client.console_2059[0].direct_access_grants_enabled &&
      length(keycloak_openid_client_optional_scopes.console_2059[0].optional_scopes) == 0 &&
      one(keycloak_openid_client_default_scopes.console_2059[0].default_scopes) == "basic" &&
      keycloak_openid_audience_protocol_mapper.console_2059[0].included_custom_audience == "openbao-console-2059" &&
      keycloak_openid_hardcoded_claim_protocol_mapper.console_2059["console_2059_holder"].claim_value == keycloak_user.staff["samuel"].id &&
      keycloak_openid_hardcoded_claim_protocol_mapper.console_2059["console_2059_run"].claim_value == "53078342034" &&
      keycloak_openid_hardcoded_claim_protocol_mapper.console_2059["console_2059_release"].claim_value == "cb9a7e723877c238e6d3acc125f623a875baffc5" &&
      keycloak_openid_hardcoded_claim_protocol_mapper.console_2059["console_2059_confirmation"].claim_value == "366fdc890dd13b07335d4af441449896d7999df1647fbb5df06ccd204be22e7e" &&
      keycloak_openid_hardcoded_claim_protocol_mapper.console_2059["console_2059_action"].claim_value == "console-production/artifacts-2059"
    )
    error_message = "Check exact release and temporary Staff resources."
  }
}

run "withdraw" {
  command = apply
  plan_options {
    target = [
      keycloak_openid_client.console_2059,
      keycloak_openid_client_default_scopes.console_2059,
      keycloak_openid_audience_protocol_mapper.console_2059,
      keycloak_openid_hardcoded_claim_protocol_mapper.console_2059,
      keycloak_openid_client_optional_scopes.console_2059,
    ]
  }
  assert {
    condition = (
      length(keycloak_openid_client.console_2059) == 0 &&
      length(keycloak_openid_client_default_scopes.console_2059) == 0 &&
      length(keycloak_openid_audience_protocol_mapper.console_2059) == 0 &&
      length(keycloak_openid_hardcoded_claim_protocol_mapper.console_2059) == 0 &&
      length(keycloak_openid_client_optional_scopes.console_2059) == 0
    )
    error_message = "Check exact release and temporary Staff resources."
  }
}
