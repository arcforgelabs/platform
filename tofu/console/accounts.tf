# Customer accounts in the console Worker. The Worker reads
# and sets account roles in Keycloak through the narrow admin route
# (tofu/keycloak-host admin-api.tf) with the console-accounts key
# (tofu/keycloak accounts.tf). All or none: until every value is set and the
# order database is bound, the Worker gets none of them, its account routes
# answer 404 and the Team page stays on demo data.

variable "reef_diagnostics" {
  type        = bool
  description = "Enable the Reef channel check only after the database and runner are ready."
  default     = false
}

variable "keycloak_admin_origin" {
  type        = string
  description = "tofu/keycloak-host output admin_api_origin, e.g. https://accounts-admin.arcforge.au. Empty: no account routes."
  default     = ""

  validation {
    condition     = var.keycloak_admin_origin == "" || can(regex("^https://[a-z0-9.-]+$", var.keycloak_admin_origin))
    error_message = "Give https:// and a host name only, with no path."
  }
}

variable "keycloak_issuer" {
  type        = string
  description = "tofu/keycloak output issuer. The Worker gets its Keycloak token there."
  default     = "https://accounts.arcforge.au/realms/arcforge"
}

# From OpenBao secret/keycloak-customer/console-accounts-client and
# admin-api-token, placed in apply/console.env by the fixed job
# platform-console account-values (README, "The Worker contract").
variable "keycloak_client_secret" {
  type      = string
  sensitive = true
  default   = ""
}

variable "keycloak_access_client_id" {
  type      = string
  sensitive = true
  default   = ""
}

variable "keycloak_access_client_secret" {
  type      = string
  sensitive = true
  default   = ""
}

variable "staff_account_id" {
  type        = string
  description = "tofu/keycloak output internal_account_id: the Arc Forge account, whose members are staff. Not secret, fixed for ever, so it is the default. Empty: nobody is staff."
  default     = "c235hc"

  validation {
    condition     = var.staff_account_id == "" || can(regex("^c[0-9a-hjkmnp-tv-z]{5}$", var.staff_account_id))
    error_message = "Give an account ID: c and five Crockford base 32 characters."
  }
}

locals {
  # And only with the order database bound: the Worker writes its audit log
  # of account changes there (ui/worker/audit.ts writes nothing without
  # CHECKOUT_DB), so account writes never run unaudited.
  accounts_on = alltrue([
    var.order_db_bound,
    var.keycloak_admin_origin != "",
    var.keycloak_client_secret != "",
    var.keycloak_access_client_id != "",
    var.keycloak_access_client_secret != "",
  ])
  account_bindings = local.accounts_on ? concat([
    { type = "plain_text", name = "KEYCLOAK_ADMIN_ORIGIN", text = var.keycloak_admin_origin },
    { type = "plain_text", name = "KEYCLOAK_ISSUER", text = var.keycloak_issuer },
    { type = "plain_text", name = "KEYCLOAK_CLIENT_ID", text = "console-accounts" },
    # The write guard: a write must come from the console's own page.
    { type = "plain_text", name = "CONSOLE_ORIGIN", text = "https://${var.hostname}" },
    { type = "secret_text", name = "KEYCLOAK_CLIENT_SECRET", text = var.keycloak_client_secret },
    { type = "secret_text", name = "KEYCLOAK_ACCESS_CLIENT_ID", text = var.keycloak_access_client_id },
    { type = "secret_text", name = "KEYCLOAK_ACCESS_CLIENT_SECRET", text = var.keycloak_access_client_secret },
    ], var.staff_account_id == "" ? [] : [
    { type = "plain_text", name = "STAFF_ACCOUNT_ID", text = var.staff_account_id },
    { type = "plain_text", name = "REEF_DIAGNOSTICS", text = var.reef_diagnostics ? "cw42km" : "off" },
  ]) : []
}
