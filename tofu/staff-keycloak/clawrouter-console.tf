# Browser POST only. Staff endpoints stay private. No shared client with staging.
variable "clawrouter_console_enabled" {
  type    = bool
  default = false
}

resource "keycloak_saml_client" "clawrouter_console" {
  count     = var.clawrouter_console_enabled ? 1 : 0
  realm_id  = keycloak_realm.staff.id
  client_id = "https://arcforgelabs.cloudflareaccess.com/cdn-cgi/access/callback"
  name      = "ClawRouter Console (private Staff)"
  enabled   = true

  assertion_consumer_post_url = "https://arcforgelabs.cloudflareaccess.com/cdn-cgi/access/callback"
  valid_redirect_uris         = ["https://arcforgelabs.cloudflareaccess.com/cdn-cgi/access/callback"]

  name_id_format       = "email"
  force_name_id_format = true

  sign_assertions           = true
  sign_documents            = true
  signature_algorithm       = "RSA_SHA256"
  force_post_binding        = true
  client_signature_required = false
  encrypt_assertions        = false
  front_channel_logout      = false
  include_authn_statement   = true
  full_scope_allowed        = false

  authentication_flow_binding_overrides {
    browser_id = keycloak_authentication_flow.staff_browser.id
  }

  extra_config = {
    "saml.assertion.lifespan"     = tostring(var.saml_session.assertion_lifespan_seconds)
    "client.session.idle.timeout" = tostring(var.saml_session.client_idle_seconds)
    "client.session.max.lifespan" = tostring(var.saml_session.client_max_seconds)
  }

  depends_on = [keycloak_authentication_execution.staff_passkey]
}

# Send no default realm scopes or admin roles.
resource "keycloak_saml_client_default_scopes" "clawrouter_console" {
  count          = var.clawrouter_console_enabled ? 1 : 0
  realm_id       = keycloak_realm.staff.id
  client_id      = keycloak_saml_client.clawrouter_console[count.index].id
  default_scopes = []
}

resource "keycloak_saml_user_property_protocol_mapper" "clawrouter_staff" {
  count                      = var.clawrouter_console_enabled ? 1 : 0
  realm_id                   = keycloak_realm.staff.id
  client_id                  = keycloak_saml_client.clawrouter_console[count.index].id
  name                       = "ClawRouter Staff username"
  user_property              = "username"
  saml_attribute_name        = "staff_username"
  saml_attribute_name_format = "Basic"
}
