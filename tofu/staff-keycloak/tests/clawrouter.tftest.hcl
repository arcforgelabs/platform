mock_provider "keycloak" {}
variables {
  state_passphrase = "synthetic-state-passphrase-0000000000000000"
}

run "private_staff_disabled" {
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
  variables {
    clawrouter_console_enabled = true
  }
  assert {
    condition = (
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
