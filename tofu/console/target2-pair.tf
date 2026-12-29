# Explicit one-trial phases. No namespace or Access resource in normal use.
variable "target2_pair" {
  type = object({
    phase     = string
    order     = string
    hold      = string
    candidate = string
  })
  default = null
  validation {
    condition = var.target2_pair == null ? true : try(
      contains(["connect", "disconnect", "retire"], var.target2_pair.phase) &&
      var.target2_pair.order != var.target2_pair.hold &&
      alltrue([for id in [var.target2_pair.order, var.target2_pair.hold] :
      can(regex("^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$", id))]) &&
    can(regex("^[a-f0-9]{40}$", var.target2_pair.candidate)), false)
    error_message = "Target 2 requires a reviewed order, independent hold, phase and exact candidate."
  }
}

locals {
  target2_box = try(var.target2_pair.phase == "connect", false) ? 1 : 0
  target2_bindings = local.target2_box == 1 ? [
    { type = "durable_object_namespace", name = "TARGET2_PAIR", class_name = "Target2Pair" },
    { type = "secret_text", name = "TARGET2_HOLD", text = var.target2_pair.hold },
    { type = "plain_text", name = "TARGET2_BOX_AUD", text = cloudflare_zero_trust_access_application.target2_box[0].aud },
    { type = "secret_text", name = "TARGET2_BOX_CLIENT", text = cloudflare_zero_trust_access_service_token.target2_box[0].client_id },
  ] : []
}

# Retain the initial binding across all phases. Changing the selection
# cannot relabel an issued credential or target another cleanup.
resource "terraform_data" "target2_identity" {
  count = var.target2_pair == null ? 0 : 1
  input = [var.target2_pair.order, var.target2_pair.hold, var.target2_pair.candidate]
  lifecycle {
    ignore_changes = [input]
    precondition {
      condition     = var.console_bundle_dir != "" && var.serve_hostname && var.hostname == "platform.arcforge.au"
      error_message = "Target 2 needs the served Console bundle in all phases."
    }
    postcondition {
      condition     = self.input == [var.target2_pair.order, var.target2_pair.hold, var.target2_pair.candidate]
      error_message = "Target 2 cannot change its order, hold or candidate."
    }
  }
}

resource "cloudflare_zero_trust_access_service_token" "target2_box" {
  count      = local.target2_box
  depends_on = [terraform_data.target2_identity]

  account_id = var.account_id
  name       = "Target 2 Test cmanat to Console pair only"
  duration   = "1h"
}

resource "cloudflare_zero_trust_access_policy" "target2_box" {
  count = local.target2_box

  account_id = var.account_id
  name       = "Target 2 Test box only"
  decision   = "non_identity"
  include    = [{ service_token = { token_id = cloudflare_zero_trust_access_service_token.target2_box[0].id } }]
}

resource "cloudflare_zero_trust_access_application" "target2_box" {
  count = local.target2_box

  account_id = var.account_id
  type       = "self_hosted"
  name       = "Target 2 Test pair"
  domain     = "${var.hostname}/api/target2/box-pair"
  destinations = [{
    type = "public"
    uri  = "${var.hostname}/api/target2/box-pair"
  }]

  app_launcher_visible = false
  session_duration     = "1h"

  policies = [
    { id = cloudflare_zero_trust_access_policy.target2_box[0].id, precedence = 1 },
  ]
}


# Only the box identity. The provider key remains on the gateway.
output "target2_box_access" {
  sensitive = true
  value = local.target2_box == 0 ? null : {
    order         = var.target2_pair.order
    candidate     = var.target2_pair.candidate
    hold          = var.target2_pair.hold
    client_id     = cloudflare_zero_trust_access_service_token.target2_box[0].client_id
    client_secret = cloudflare_zero_trust_access_service_token.target2_box[0].client_secret
  }
}
