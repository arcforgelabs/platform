variable "managed_connector_api" {
  type        = bool
  default     = false
  description = "Enable the connector-only Cloudflare Access application on the console."
}

variable "order_agent_setup" {
  type        = bool
  default     = false
  description = "Offer profile setup in checkout after newly built Gateways can connect."
}

variable "connector_push" {
  type        = bool
  default     = false
  description = "Enable authenticated push notifications for the existing connector sync routes."
}

# Both boundaries require a machine identity. Access validates the credential
# and the Worker permits only the exact client ID already bound to a box.
resource "cloudflare_zero_trust_access_policy" "connector" {
  count = var.managed_connector_api ? 1 : 0

  account_id = var.account_id
  name       = "Platform console connector API service authentication"
  decision   = "non_identity"
  include    = [{ any_valid_service_token = {} }]
}

resource "cloudflare_zero_trust_access_application" "connector" {
  count = var.managed_connector_api ? 1 : 0

  account_id = var.account_id
  type       = "self_hosted"
  name       = "Platform console connector API"
  domain     = "${var.hostname}/api/connector"
  destinations = [{
    type = "public"
    uri  = "${var.hostname}/api/connector"
  }]
  app_launcher_visible = false
  session_duration     = "1h"
  policies             = [{ id = cloudflare_zero_trust_access_policy.connector[0].id, precedence = 1 }]
}

locals {
  connector_push = var.managed_connector_api && var.connector_push
  connector_bindings = concat(
    var.managed_connector_api ? [
      { type = "plain_text", name = "CONNECTOR_ACCESS_AUD", text = cloudflare_zero_trust_access_application.connector[0].aud },
    ] : [],
    var.managed_connector_api && var.order_agent_setup ? [
      { type = "plain_text", name = "ORDER_AGENT_SETUP_ENABLED", text = "true" },
    ] : [],
    local.connector_push ? [
      { type = "durable_object_namespace", name = "CONNECTOR_EVENTS", class_name = "ConnectorUpdates" },
    ] : [],
  )
}
