# The console database on PlanetScale Postgres (#1909, plan
# docs/plans/planetscale-postgres.md). Cloudflare bills it; the database is
# made once in the Cloudflare dashboard (Samuel's one sitting), in Sydney
# (aws-ap-southeast-2), high availability PS-5.
#
# The Worker reaches it through Hyperdrive. Three configs, each its own
# login (ui/worker/pg/roles.ts):
#   CONSOLE_PG         console_app_login_<slot>: account pages, row-level
#                      security.
#   CONSOLE_PG_SYSTEM  console_system_login_<slot>: runner, webhooks, staff.
#   CONSOLE_PG_ADMIN   Cloudflare-managed PlanetScale credentials, only while
#                      console_pg_setup is true: the runner API's pg/setup
#                      and pg/copy (ui/worker/pg/setup.ts) make the roles and
#                      tables and copy D1 in. No person and no gateway file
#                      sees a database password.
#
# Each scope has two logins, slots a and b, so a password changes with no
# outage: the configs use the slot in console_pg_slot, and the other slot
# is idle. Rotation (console_pg_setup on): taint the idle slot's
# random_password, apply, console-pg-setup (it sets all four logins), then
# apply with console_pg_slot set to that slot. Then taint the old slot too.
#
# Order (each one apply, by the gateway journal):
#   1. console_pg_setup = true: the admin config, and the two login
#      passwords as Worker secrets. Then console-pg-setup, console-pg-count.
#   2. console_write_freeze = true: the console reads only. Then
#      console-pg-copy (it writes only during the freeze).
#   3. console_pg = true, the freeze still on: data.ts reads Postgres.
#      Then console-pg-count: every table must match.
#   4. console_write_freeze = false: writes go to Postgres. Then the
#      checks, then the runner halt ends.
#   5. After 14 days: console_pg_setup = false. The admin config goes.
# While console_pg is on, every console apply is followed by
# console-pg-setup (it applies new Postgres migrations).
# Rollback (console_pg_setup still on): console_write_freeze = true, then
# console-pg-copy-back (Postgres rows back to D1), then console_pg = false
# and console_write_freeze = false. D1 stays bound all the time.

variable "planetscale_organization" {
  # Linked by the Cloudflare dashboard sitting, 27 Nov 2026.
  type        = string
  description = "The PlanetScale organization that Cloudflare linked (the dashboard shows it). Not a secret."
  default     = "samuel-arcforge"
}

variable "console_pg_database" {
  type        = string
  description = "The PlanetScale database name, made in the Cloudflare dashboard."
  default     = "arcforge-console"
}

variable "console_pg_host" {
  type        = string
  description = "The PlanetScale database host for the two login configs (the PlanetScale dashboard, Connect). Not a secret."
  default     = ""

  validation {
    condition     = var.console_pg_host == "" || can(regex("^[a-z0-9.-]+\\.[a-z]{2,}$", var.console_pg_host))
    error_message = "console_pg_host is a host name, with no scheme, port, user or password."
  }
}

variable "console_pg_setup" {
  # Step 1 of the order above: on in code since the database was made, 27 Nov 2026.
  type        = bool
  description = "Bind CONSOLE_PG_ADMIN and the two login passwords, for the runner API's pg/setup and pg/copy. Turn off after the cutover."
  default     = true

  validation {
    condition     = !var.console_pg_setup || var.planetscale_organization != ""
    error_message = "console_pg_setup needs planetscale_organization."
  }
}

variable "console_pg" {
  type        = bool
  description = "Bind CONSOLE_PG and CONSOLE_PG_SYSTEM: the Worker then uses PlanetScale, not D1. Only after pg/setup and pg/copy passed."
  default     = false

  validation {
    condition     = !var.console_pg || var.console_pg_host != ""
    error_message = "console_pg needs console_pg_host."
  }
}

variable "console_pg_slot" {
  type        = string
  description = "The login slot (a or b) the two Hyperdrive configs use. Flip it to finish a password rotation."
  default     = "a"

  validation {
    condition     = contains(["a", "b"], var.console_pg_slot)
    error_message = "console_pg_slot is a or b."
  }
}

variable "console_write_freeze" {
  type        = bool
  description = "The cutover's write freeze: the console reads but refuses every write (503, Retry-After), so D1 holds still for pg/copy. On only for the minutes of the cutover."
  default     = false
}

locals {
  pg_any = var.console_pg || var.console_pg_setup
}

# Register rows console-pg-app-login and console-pg-system-login
# (docs/secrets/register.toml): one password per scope and slot. Rotate the
# idle slot only (see the header).
resource "random_password" "console_pg" {
  for_each = local.pg_any ? toset(["app_a", "app_b", "system_a", "system_b"]) : toset([])

  length  = 48
  special = false
}

resource "cloudflare_hyperdrive_config" "console_pg_admin" {
  count = var.console_pg_setup ? 1 : 0

  account_id = var.account_id
  name       = "arcforge-console-admin"
  integration = jsonencode({
    provider             = "planetscale"
    organization_name    = var.planetscale_organization
    database_name        = var.console_pg_database
    database_branch_name = "main"
    scheme               = "postgresql"
  })
  # Setup and copy must read what they just wrote.
  caching = { disabled = true }
  # One job at a time; leave the database's connections to the logins.
  origin_connection_limit = 5

  lifecycle {
    # With an integration, Cloudflare fills in the origin it manages (host,
    # user, database) and returns it. This config sets no origin, so the
    # next plan would try to remove it: an update that never settles
    # (#1932 apply job 20261127T120732Z-44073be3, second plan 0/1/0).
    ignore_changes = [origin]
  }
}

resource "cloudflare_hyperdrive_config" "console_pg" {
  for_each = var.console_pg ? toset(["app", "system"]) : toset([])

  account_id = var.account_id
  name       = "arcforge-console-${each.key}"
  origin = {
    scheme   = "postgresql"
    host     = var.console_pg_host
    port     = 5432
    database = "postgres"
    user     = "console_${each.key}_login_${var.console_pg_slot}"
    password = random_password.console_pg["${each.key}_${var.console_pg_slot}"].result
  }
  # Roles, billing and job pages must show fresh rows. V0 load is small.
  caching = { disabled = true }
  # TLS: Hyperdrive's default (require) checks the server certificate
  # against public roots. verify-full also checks the host name but needs
  # an uploaded CA (open check in the plan).
  # The three configs together stay well under the PS-5's connections.
  origin_connection_limit = each.key == "app" ? 20 : 10
}

locals {
  pg_bindings = concat(
    var.console_write_freeze ? [
      { type = "plain_text", name = "CONSOLE_WRITE_FREEZE", text = "true" },
    ] : [],
    var.console_pg ? [
      { type = "hyperdrive", name = "CONSOLE_PG", id = cloudflare_hyperdrive_config.console_pg["app"].id },
      { type = "hyperdrive", name = "CONSOLE_PG_SYSTEM", id = cloudflare_hyperdrive_config.console_pg["system"].id },
    ] : [],
    var.console_pg_setup ? [
      { type = "hyperdrive", name = "CONSOLE_PG_ADMIN", id = cloudflare_hyperdrive_config.console_pg_admin[0].id },
    ] : [],
    # PG_APP_A_PASSWORD, PG_APP_B_PASSWORD, PG_SYSTEM_A_PASSWORD, PG_SYSTEM_B_PASSWORD
    var.console_pg_setup ? [
      for k in sort(keys(random_password.console_pg)) :
      { type = "secret_text", name = "PG_${upper(k)}_PASSWORD", text = random_password.console_pg[k].result }
    ] : [],
  )
}
