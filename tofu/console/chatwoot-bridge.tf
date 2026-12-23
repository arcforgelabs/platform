# The cloud inbox bridge runs independently of the optional website widget.
variable "chatwoot_bridge" {
  description = "Chatwoot Cloud account and support inboxes served by the Platform bridge."
  type = object({
    origin            = optional(string, "https://app.chatwoot.com")
    account_id        = number
    inbox_ids         = list(number)
    platform_inbox_id = optional(number)
    # Enable only after confirming POST custom_attributes supports merge on this desk.
    title_merge = optional(bool, false)
  })
  default = null

  validation {
    condition = var.chatwoot_bridge == null ? true : (
      can(regex("^https://[a-z0-9-]+(\\.[a-z0-9-]+)+$", var.chatwoot_bridge.origin)) &&
      var.chatwoot_bridge.account_id > 0 &&
      floor(var.chatwoot_bridge.account_id) == var.chatwoot_bridge.account_id &&
      length(var.chatwoot_bridge.inbox_ids) > 0 &&
      alltrue([for id in var.chatwoot_bridge.inbox_ids : id > 0 && floor(id) == id]) &&
      (var.chatwoot_bridge.platform_inbox_id == null ? true : contains(var.chatwoot_bridge.inbox_ids, var.chatwoot_bridge.platform_inbox_id))
    )
    error_message = "Give an HTTPS host origin and positive integer account and inbox IDs."
  }
}

variable "chatwoot_bridge_webhook_secret" {
  description = "Chatwoot Cloud webhook signing secret from the console apply environment."
  type        = string
  sensitive   = true
  default     = ""
}

variable "chatwoot_bridge_api_token" {
  description = "Chatwoot Cloud API token from the console apply environment."
  type        = string
  sensitive   = true
  default     = ""
}

variable "chatwoot_bridge_platform_identity_key" {
  description = "HMAC key for identity verification in the Platform Chatwoot API inbox."
  type        = string
  sensitive   = true
  default     = ""
}

resource "random_password" "chatwoot_bridge_destination" {
  length  = 48
  special = false
}

locals {
  chatwoot_bridge_on = var.chatwoot_bridge != null
  chatwoot_bridge_bindings = [for binding in [
    { type = "plain_text", name = "CHATWOOT_BRIDGE_TITLE_MERGE", text = "true", set = try(var.chatwoot_bridge.title_merge, false) },
    { type = "plain_text", name = "CHATWOOT_BRIDGE_URL", text = try(var.chatwoot_bridge.origin, "") },
    { type = "plain_text", name = "CHATWOOT_BRIDGE_ACCOUNT_ID", text = tostring(try(var.chatwoot_bridge.account_id, "")) },
    { type = "plain_text", name = "CHATWOOT_BRIDGE_INBOX_IDS", text = join(",", try(var.chatwoot_bridge.inbox_ids, [])) },
    { type = "plain_text", name = "CHATWOOT_BRIDGE_PLATFORM_INBOX_ID", text = tostring(try(var.chatwoot_bridge.platform_inbox_id, null)), set = try(var.chatwoot_bridge.platform_inbox_id != null, false) },
    { type = "secret_text", name = "CHATWOOT_WEBHOOK_SECRET", text = var.chatwoot_bridge_webhook_secret, set = nonsensitive(var.chatwoot_bridge_webhook_secret != "") },
    { type = "secret_text", name = "CHATWOOT_BRIDGE_API_TOKEN", text = var.chatwoot_bridge_api_token, set = nonsensitive(var.chatwoot_bridge_api_token != "") },
    { type = "secret_text", name = "CHATWOOT_BRIDGE_PLATFORM_IDENTITY_KEY", text = var.chatwoot_bridge_platform_identity_key, set = nonsensitive(var.chatwoot_bridge_platform_identity_key != "") },
  ] : { for key, value in binding : key => value if key != "set" } if local.chatwoot_bridge_on && try(binding.set, true)]
  chatwoot_bridge_destination_bindings = local.chatwoot_bridge_on ? [
    { type = "secret_text", name = "CHATWOOT_BRIDGE_DESTINATION_KEY", text = random_password.chatwoot_bridge_destination.result }
  ] : []
}

resource "cloudflare_zero_trust_access_policy" "chatwoot_webhook" {
  count = local.chatwoot_bridge_on ? 1 : 0

  account_id = var.account_id
  name       = "Platform Chatwoot webhook: verified by the Worker"
  decision   = "bypass"
  include    = [{ everyone = {} }]
}

resource "cloudflare_zero_trust_access_application" "chatwoot_webhook" {
  count = local.chatwoot_bridge_on ? 1 : 0

  account_id           = var.account_id
  type                 = "self_hosted"
  name                 = "Platform Chatwoot webhook"
  domain               = "${var.hostname}/webhooks/chatwoot"
  app_launcher_visible = false

  policies = [{
    id         = cloudflare_zero_trust_access_policy.chatwoot_webhook[0].id
    precedence = 1
  }]
}
