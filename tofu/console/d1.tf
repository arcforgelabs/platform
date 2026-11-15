# The console's D1 order database (platform#1078): paid orders, the runner's
# record of each order, the account audit and credit rows. Its tables are
# ui/worker/migrations, applied in their pinned order (SHA256SUMS) by the
# installed gateway job platform-console migrate (scripts/console/migrate.py).
#
# Two steps, so the Worker never sees a database without its tables:
#   1. order_db = true makes the empty database. Then run the migrate job.
#   2. order_db_bound = true gives the Worker the CHECKOUT_DB binding.
# The apply key needs D1 Write first (README, Credentials).

variable "order_db" {
  type        = bool
  description = "Make the console's D1 order database."
  default     = true
}

variable "order_db_bound" {
  type        = bool
  description = "Bind the order database to the Worker as CHECKOUT_DB. Set only after the migrate job verified every migration."
  # true since Deploy #1294 (#1166 step 12): the migrate job verified 0001 to
  # 0007 on Deploy #1265; that record runs 0008 before its apply.
  default = true

  validation {
    condition     = !var.order_db_bound || var.order_db
    error_message = "order_db_bound needs order_db: there is no database to bind."
  }
}

resource "cloudflare_d1_database" "orders" {
  count = var.order_db ? 1 : 0

  account_id = var.account_id
  name       = "arcforge-console-orders"
  # Customers and the team are in Australia.
  primary_location_hint = "oc"
  read_replication      = { mode = "disabled" }

  # Orders and payments: an agent never removes it (no hard delete).
  lifecycle { prevent_destroy = true }
}

locals {
  order_db_bindings = var.order_db_bound ? [
    { type = "d1", name = "CHECKOUT_DB", id = cloudflare_d1_database.orders[0].id },
  ] : []
}

# Read by scripts/console/migrate.py through platform-tofu list-outputs.
output "order_database_id" {
  description = "The order database's ID, or null."
  value       = var.order_db ? cloudflare_d1_database.orders[0].id : null
}
