# Bind only the isolated store created for this order. The runner publishes the first quote.
variable "dev_credit" {
  default = null
  type = object({
    # Omit unless the runner separately proves the same price and delivery capability.
    backup_hourly_e8 = optional(number)
    database         = string
    account_id       = string
    box_id           = string
    buyer_uid        = string
    order_id         = string
  })
  validation {
    condition = var.dev_credit == null ? true : try(
      (var.dev_credit.backup_hourly_e8 == null ? true : (var.dev_credit.backup_hourly_e8 > 0 && floor(var.dev_credit.backup_hourly_e8) == var.dev_credit.backup_hourly_e8)) &&
      var.dev_credit.account_id == "chqdyg" &&
      can(regex("^b[0-9a-hjkmnp-tv-z]{5}$", var.dev_credit.box_id)) &&
      length(distinct([var.dev_credit.database, var.dev_credit.buyer_uid, var.dev_credit.order_id])) == 3 &&
    alltrue([for id in [var.dev_credit.database, var.dev_credit.buyer_uid, var.dev_credit.order_id] : can(regex("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", id))]), false)
    error_message = "Pin the dev owner, one fresh server and one order to the dedicated store."
  }
}
locals {
  dev_credit_bindings = var.dev_credit == null ? [] : [
    { type = "d1", name = "DEV_CREDIT_DB", id = var.dev_credit.database },
    { type = "plain_text", name = "DEV_CREDIT_SETTINGS", text = jsonencode({ for k, v in var.dev_credit : k => v if k != "database" }) }
  ]
}

# Create and verify the store in a separate plan before exposing the offer.
# Clearing dev_credit unbinds the Worker without deleting its audit history.
variable "dev_credit_store_order" {
  type    = string
  default = null
  validation {
    condition     = var.dev_credit_store_order == null || can(regex("^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$", var.dev_credit_store_order))
    error_message = "The store requires a fresh version 4 dev order UUID."
  }
}

resource "cloudflare_d1_database" "dev_credit" {
  count                 = var.dev_credit_store_order == null ? 0 : 1
  account_id            = var.account_id
  name                  = "dev-credit-${var.dev_credit_store_order}"
  primary_location_hint = "oc"
  read_replication      = { mode = "disabled" }
  lifecycle {
    prevent_destroy = true
    precondition {
      condition     = var.order_db_bound && var.hostname == "platform.arcforge.au"
      error_message = "Dev credit requires the production Console order database to be identified."
    }
  }
}

output "dev_credit_store_id" {
  value = one(cloudflare_d1_database.dev_credit[*].id)
}
