mock_provider "keycloak" {}
variables {
  state_passphrase = "synthetic-state-passphrase-0000000000000000"
}

run "private_staff_disabled" {
  variables { clawrouter_console_enabled = false }
  command = plan
  plan_options { target = [keycloak_saml_client_default_scopes.clawrouter_console, keycloak_saml_user_property_protocol_mapper.clawrouter_staff] }
  assert {
    condition     = length(keycloak_saml_client.clawrouter_console) == 0
    error_message = "The Staff client must require separate activation."
  }
}
run "private_staff" {
  command = plan
  plan_options { target = [keycloak_saml_client_default_scopes.clawrouter_console, keycloak_saml_user_property_protocol_mapper.clawrouter_staff] }
  assert {
    condition = (
      length(keycloak_saml_client.clawrouter_console) == 1 &&
      length(keycloak_saml_client_default_scopes.clawrouter_console[0].default_scopes) == 0 &&
      keycloak_saml_client.clawrouter_console[0].client_id == keycloak_saml_client.clawrouter_console[0].assertion_consumer_post_url &&
      keycloak_saml_client.clawrouter_console[0].force_post_binding &&
      keycloak_saml_client.clawrouter_console[0].sign_documents &&
      keycloak_saml_client.clawrouter_console[0].sign_assertions &&
      keycloak_saml_client.clawrouter_console[0].name_id_format == "email" &&
      !keycloak_saml_client.clawrouter_console[0].full_scope_allowed &&
      one(keycloak_saml_client.clawrouter_console[0].valid_redirect_uris) == "https://arcforgelabs.cloudflareaccess.com/cdn-cgi/access/callback" &&
      keycloak_saml_user_property_protocol_mapper.clawrouter_staff[0].user_property == "username" &&
      keycloak_authentication_execution.staff_passkey.authenticator == "webauthn-authenticator-passwordless" &&
      keycloak_authentication_execution.staff_passkey.requirement == "REQUIRED"
    )
    error_message = "Require Staff passkeys, one callback and signed identity."
  }
}
