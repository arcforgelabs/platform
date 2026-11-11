# Arc Forge's own boxes in the console (thread "Use Platform console for our
# own boxes"). They are boxes of the Arc Forge account (staff_account_id), so
# its Owner and Admins set each box's user list on the account's boxes page,
# as a customer does. They have no customer file: each is built by its own
# stack, which holds the same box ID (local.box) and reads the user list from
# Keycloak when its account_access is on.

variable "internal_boxes" {
  type = list(object({
    id       = string
    label    = string
    hostname = string
  }))
  description = "Arc Forge's own boxes, shown under the Arc Forge account. IDs from scripts/customers/client-id new --box; they are reserved there. Not secret."
  default = [
    { id = "bvmb6e", label = "RoboForge", hostname = "team.arcforge.space" }, # tofu/work-gateway
    { id = "bhkbde", label = "Aegis", hostname = "aegis.arcforge.au" },       # tofu/maintenance-gateway
  ]

  validation {
    condition     = alltrue([for b in var.internal_boxes : can(regex("^b[0-9a-hjkmnp-tv-z]{5}$", b.id))]) && length(distinct(var.internal_boxes[*].id)) == length(var.internal_boxes)
    error_message = "Give each box its own box ID: b and five Crockford base 32 characters."
  }
}

locals {
  # No Arc Forge account: no record, so nobody sees these boxes.
  internal_claws = var.staff_account_id == "" ? [] : [
    for b in var.internal_boxes : {
      name     = b.id
      label    = b.label
      hostname = b.hostname
      groups   = ["claw:${b.id}"]
      account  = var.staff_account_id
    }
  ]
}

check "internal_box_ids_are_not_customer_boxes" {
  assert {
    condition     = length(setintersection(toset(local.claws[*].name), toset(var.internal_boxes[*].id))) == 0
    error_message = "A customer file uses the box ID of an Arc Forge box."
  }
}
