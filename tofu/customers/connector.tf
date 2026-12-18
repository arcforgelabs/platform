# Connector credentials follow the lifetime of the paid box's own state.
# The shared build identity is only used by the controller for SSH.
variable "managed_connector_enrollment" {
  type        = bool
  default     = false
  description = "Mint an independent console connector Access token in each paid box's own state."
}

resource "cloudflare_zero_trust_access_service_token" "connector" {
  for_each = {
    for id, box in local.state_boxes : id => box
    if var.managed_connector_enrollment && !local.shared && try(box.order != null, false)
  }

  account_id = var.account_id
  name       = "Arc Forge console connector (${each.key})"
  duration   = "2160h"
}

# Exact named output admitted for the order runner. It never gets the secret.
output "connector_client_id" {
  description = "The connector client ID for the box in this workspace."
  value       = one(values(cloudflare_zero_trust_access_service_token.connector)[*].client_id)
}
