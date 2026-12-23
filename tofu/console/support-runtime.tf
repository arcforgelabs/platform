# The private broker is deployed separately. Its default RPC entrypoint is fixed
# so an environment value cannot redirect ticket data to another service.
variable "support_runtime" {
  description = "Opt into private staff drafts for one registered staff box and OpenClaw agent. Null removes all six bindings."
  type = object({
    connector_access_aud = string
    portal               = string
    locale               = string
    agent_id             = string
    box                  = string
  })
  default = null

  validation {
    condition = var.support_runtime == null ? true : (
      can(regex("^[0-9a-f]{64}$", var.support_runtime.connector_access_aud)) &&
      can(regex("^[a-zA-Z0-9_-]{1,120}$", var.support_runtime.portal)) &&
      can(regex("^[a-z]{2,3}(-[a-zA-Z]{2,4})?$", var.support_runtime.locale)) &&
      can(regex("^[a-z0-9][a-z0-9_-]{0,63}$", var.support_runtime.agent_id)) &&
      can(regex("^b[0-9a-hjkmnp-tv-z]{5}$", var.support_runtime.box))
    )
    error_message = "Supply a connector application audience, Help Center portal and locale, canonical OpenClaw agent ID and staff box ID."
  }

  validation {
    condition = var.support_runtime == null ? true : (
      var.console_bundle_dir != "" && var.order_db_bound && var.staff_account_id != "" &&
      var.staff_step_up && try(var.chatwoot_bridge.platform_inbox_id != null, false)
    )
    error_message = "Private drafts require the console bundle, database, staff account, step-up and Chatwoot Platform inbox."
  }
}

locals {
  # The gateway's read-only plan omits the apply-only account and desk secrets.
  # In that case keep the connector API and private RPC disabled together.
  support_runtime_ready = var.support_runtime != null && local.accounts_on && (
    var.chatwoot_bridge_api_token != "" &&
    var.chatwoot_bridge_webhook_secret != "" &&
    var.chatwoot_bridge_platform_identity_key != ""
  )
  support_runtime_bindings = local.support_runtime_ready ? [
    { type = "service", name = "SUPPORT_RUNTIME", service = "arcforge-support-broker" },
    { type = "plain_text", name = "CONNECTOR_ACCESS_AUD", text = var.support_runtime.connector_access_aud },
    { type = "plain_text", name = "SUPPORT_DRAFT_PORTAL", text = var.support_runtime.portal },
    { type = "plain_text", name = "SUPPORT_DRAFT_LOCALE", text = var.support_runtime.locale },
    { type = "plain_text", name = "SUPPORT_DRAFT_AGENT_ID", text = var.support_runtime.agent_id },
    { type = "plain_text", name = "SUPPORT_DRAFT_BOX", text = var.support_runtime.box },
  ] : []
}
