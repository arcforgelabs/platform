# The pilot requires a separately approved, empty store with dev-credit.sql applied.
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
