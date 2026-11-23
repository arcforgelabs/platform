# The support desk (Citadel step 6, ui/worker/support-desk.ts): Chatwoot on
# chatwoot-1 (tofu/chatwoot-host). A customer gets its chat widget on the
# console page; staff get the console page /desk-panel beside each ticket.
#
# The website inbox's token is not secret (the page shows it): a pull
# request sets it after the inbox is made, and it binds the desk's address
# and the token. The inbox's identity key is secret: only apply/console.env
# holds it (TF_VAR_chatwoot_identity_key, place-copied from the inbox's
# settings; register row chatwoot-identity-key), so a hand plan from
# plan/console.env shows only that one binding left out (as Stripe's keys).
# The Worker turns the widget on only with all three. Without the token: no
# widget, no desk page, no change to the page policy.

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
  # A for over a tuple, as checkout_bindings: an empty value gives no
  # binding, never an empty one.
  support_desk_bindings = [for b in [
    { type = "plain_text", name = "CHATWOOT_URL", text = var.support_desk_url },
    { type = "plain_text", name = "CHATWOOT_WEBSITE_TOKEN", text = var.chatwoot_website_token },
    { type = "secret_text", name = "CHATWOOT_IDENTITY_KEY", text = var.chatwoot_identity_key, set = nonsensitive(var.chatwoot_identity_key != "") },
  ] : { for k, v in b : k => v if k != "set" } if var.chatwoot_website_token != "" && try(b.set, true)]
}
