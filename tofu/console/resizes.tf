# The Owner's box resize (platform#814, ui/worker/routes/resizes.ts): a paid
# Team box grows to a bigger size of the same build (catalogue/boxes.json
# grows_from), up only. The Worker gets the sizes on sale as BOX_SIZES. The
# order runner's resize stages (platform-order-runner resize_box) and its
# Stripe key's Subscriptions write must be live before a size is listed.

variable "box_resizes" {
  type        = list(string)
  description = "The catalogue sizes a box may grow to from the console (Resize box on the agent card). Only sizes with a locked price (Samuel, 26 November 2026: draft sizes are not on sale until he locks their prices). Empty: no resize."
  default     = []

  validation {
    condition     = length(var.box_resizes) == 0 || var.order_db_bound
    error_message = "box_resizes needs order_db_bound."
  }
}

locals {
  box_sizes = [for sku in var.box_resizes : {
    sku             = sku
    label           = try(local.catalogue[sku].label, null)
    price_aud_month = try(local.catalogue[sku].draft_price_aud_month, null)
    grows_from      = try(local.catalogue[sku].grows_from, [])
  }]
  resize_bindings = length(var.box_resizes) > 0 ? [
    { type = "plain_text", name = "BOX_SIZES", text = jsonencode(local.box_sizes) },
  ] : []
}

resource "terraform_data" "box_resizes_check" {
  count = length(var.box_resizes) > 0 ? 1 : 0
  lifecycle {
    precondition {
      condition = alltrue([for sku in var.box_resizes : (
        try(local.catalogue[sku].price_state, "") == "locked" &&
        length(try(local.catalogue[sku].grows_from, [])) > 0
      )])
      error_message = "Every box_resizes size is a catalogue size with grows_from and a locked price."
    }
  }
}
