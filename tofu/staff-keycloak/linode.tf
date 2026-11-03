# The SAML client for Linode Cloud Manager. Values from Linode's SP metadata,
# https://login.linode.com/saml/sp/metadata (read 26 Oct 2026):
# AuthnRequestsSigned="false", WantAssertionsSigned="true", one HTTP-POST
# Assertion Consumer Service, no logout URL, no SP signing key.
resource "keycloak_saml_client" "linode" {
  realm_id  = keycloak_realm.staff.id
  client_id = "https://login.linode.com/saml/sp"
  name      = "Linode Cloud Manager"
  enabled   = true

  assertion_consumer_post_url = "https://login.linode.com/saml/sp/login/acs"
  valid_redirect_uris         = ["https://login.linode.com/saml/sp/login/acs"]

  name_id_format       = "email"
  force_name_id_format = true

  sign_assertions     = true # Akamai requires signed assertions
  sign_documents      = true
  signature_algorithm = "RSA_SHA256"
  force_post_binding  = true
  # The SP signs no requests and has no key in its metadata.
  client_signature_required = false
  encrypt_assertions        = false
  front_channel_logout      = false
  include_authn_statement   = true
  full_scope_allowed        = false

  # Every Linode sign-in runs linode-browser: a fresh YubiKey touch.
  authentication_flow_binding_overrides {
    browser_id = keycloak_authentication_flow.linode_browser.id
  }

  extra_config = {
    "saml.assertion.lifespan"     = tostring(var.saml_session.assertion_lifespan_seconds)
    "client.session.idle.timeout" = tostring(var.saml_session.client_idle_seconds)
    "client.session.max.lifespan" = tostring(var.saml_session.client_max_seconds)
  }

  depends_on = [keycloak_authentication_execution.linode_passkey]
}

# Linode reads only the Name ID. No role or attribute goes in the assertion.
resource "keycloak_saml_client_default_scopes" "linode" {
  realm_id       = keycloak_realm.staff.id
  client_id      = keycloak_saml_client.linode.id
  default_scopes = []
}

# The certificate Linode must trust: the active saml-2026 key.
data "keycloak_realm_keys" "staff_rsa" {
  realm_id   = keycloak_realm.staff.id
  algorithms = ["RS256"]
  status     = ["ACTIVE", "PASSIVE"]

  depends_on = [keycloak_realm_keystore_rsa_generated.saml_2026]
}
