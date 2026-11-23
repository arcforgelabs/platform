# The support desk (Citadel step 6, ui/worker/support-desk.ts): Chatwoot on
# chatwoot-1 (tofu/chatwoot-host). A customer gets its chat widget on the
# console page; staff get the console page /desk-panel beside each ticket.
#
# All or none. The website inbox's token is not secret (the page shows it):
# a pull request sets it after the inbox is made. The inbox's identity key
# is secret: only apply/console.env holds it (TF_VAR_chatwoot_identity_key,
# place-copied from the inbox's settings; register row
# chatwoot-identity-key). Unset: no widget, no desk page, no change to the
# page policy.

variable "support_desk_url" {
  type        = string
  description = "The support desk's origin (tofu/chatwoot-host)."
  default     = "https://support.arcforge.au"

  validation {
    condition     = can(regex("^https://[a-z0-9-]+(\\.[a-z0-9-]+)+$", var.support_desk_url))
    error_message = "Give https:// and a host name, with no port or path."
  }
}

variable "chatwoot_website_token" {
  type        = string
  description = "The website inbox's token (Chatwoot, Inboxes, the console inbox). Not secret."
  default     = ""

  validation {
    condition     = can(regex("^([A-Za-z0-9]{8,64})?$", var.chatwoot_website_token))
    error_message = "Give the inbox's website token: 8 to 64 letters or digits."
  }
}

variable "chatwoot_identity_key" {
  type        = string
  description = "The website inbox's identity validation key. Secret: apply/console.env only."
  sensitive   = true
  default     = ""
}

locals {
  support_desk_on = var.chatwoot_website_token != "" && nonsensitive(var.chatwoot_identity_key != "")
  support_desk_bindings = local.support_desk_on ? [
    { type = "plain_text", name = "CHATWOOT_URL", text = var.support_desk_url },
    { type = "plain_text", name = "CHATWOOT_WEBSITE_TOKEN", text = var.chatwoot_website_token },
    { type = "secret_text", name = "CHATWOOT_IDENTITY_KEY", text = var.chatwoot_identity_key },
  ] : []
}
