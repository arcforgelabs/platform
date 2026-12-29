# One reviewed prepaid order. This stack never creates a trial store or
# derives its identity from the production order database.
variable "payg_test" {
  type = object({
    account       = string
    uid           = string
    order         = string
    candidate     = string
    start         = number
    expires       = number
    stripeAccount = string
    price         = string
    usageProduct  = string
    hourlyE8      = number
    holdE8        = number
    database      = string
  })
  default = null
  validation {
    condition = var.payg_test == null ? true : try(
      var.payg_test.account == "cmanat" && contains(jsondecode(file("../../catalogue/test-accounts.json")), var.payg_test.account) &&
      alltrue([for id in [var.payg_test.uid, var.payg_test.order, var.payg_test.usageProduct, var.payg_test.database] :
        can(regex("^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$", id))
      ]) && var.payg_test.uid != var.payg_test.order &&
      can(regex("^[a-f0-9]{40}$", var.payg_test.candidate)) &&
      can(regex("^acct_[A-Za-z0-9]+$", var.payg_test.stripeAccount)) &&
      can(regex("^price_[A-Za-z0-9]+$", var.payg_test.price)) &&
      var.payg_test.start > 0 && var.payg_test.start % 1000 == 0 && var.payg_test.expires % 1000 == 0 &&
      var.payg_test.expires - var.payg_test.start >= 2760000 && var.payg_test.expires - var.payg_test.start <= 3600000 &&
      var.payg_test.hourlyE8 > 0 && floor(var.payg_test.hourlyE8) == var.payg_test.hourlyE8 &&
      floor(var.payg_test.holdE8) == var.payg_test.holdE8 && var.payg_test.holdE8 >= var.payg_test.hourlyE8 &&
    var.payg_test.holdE8 <= 1818000000, false)
    error_message = "Use one Target 2 owner, order, candidate and dedicated database with a 46 to 60 minute window."
  }
}

variable "payg_test_stripe" {
  sensitive = true
  type      = string
  default   = ""
}

variable "payg_test_signature" {
  sensitive = true
  type      = string
  default   = ""
}

variable "payg_test_meter" {
  sensitive = true
  type      = string
  default   = ""
}

locals {
  payg_test_bindings = var.payg_test == null ? [] : [
    { type = "d1", name = "PAYG_TEST_DB", id = var.payg_test.database },
    { type = "plain_text", name = "PAYG_TEST_SETTINGS", text = jsonencode({ for k, v in var.payg_test : k => v if k != "database" }) },
    { type = "secret_text", name = "PAYG_TEST_STRIPE", text = var.payg_test_stripe },
    { type = "secret_text", name = "PAYG_TEST_SIGNATURE", text = var.payg_test_signature },
    { type = "secret_text", name = "PAYG_TEST_METER", text = var.payg_test_meter }
  ]
}
