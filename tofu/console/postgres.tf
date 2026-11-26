# The console database on PlanetScale Postgres (#1909, plan
# docs/plans/planetscale-postgres.md). Cloudflare bills it; the database is
# made once in the Cloudflare dashboard (Samuel's one sitting), in Sydney
# (aws-ap-southeast-2), high availability PS-5.
#
# The Worker reaches it through Hyperdrive. Three configs, each its own
# login (ui/worker/pg/roles.ts):
#   CONSOLE_PG         console_app_login: account pages, row-level security.
#   CONSOLE_PG_SYSTEM  console_system_login: runner, webhooks, staff.
#   CONSOLE_PG_ADMIN   Cloudflare-managed PlanetScale credentials, only while
#                      console_pg_setup is true: the runner API's pg/setup
#                      and pg/copy (ui/worker/pg/setup.ts) make the roles and
#                      tables and copy D1 in. No person and no gateway file
#                      sees a database password.
#
# Order (each one apply, by the gateway journal):
#   1. console_pg_setup = true: the admin config, and the two login
#      passwords as Worker secrets. Then console-pg-setup, console-pg-count.
#   2. console_write_freeze = true: the console reads only. Then
#      console-pg-copy (it writes only during the freeze).
#   3. console_pg = true and console_write_freeze = false: data.ts then
#      uses Postgres, and writes go there.
#   4. console_pg_setup = false: the admin config and the passwords go.
# Rollback: console_pg = false. D1 stays bound and is not changed. A
# forward copy then refuses: Postgres holds rows the last copy did not
# write. Keep console_pg_setup on until the 14 days end: with both flags
# off, the passwords are destroyed, and new ones need console-pg-setup.

variable "planetscale_organization" {
  type        = string
  description = "The PlanetScale organization that Cloudflare linked (the dashboard shows it). Not a secret."
  default     = ""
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
  type        = bool
  description = "Bind CONSOLE_PG_ADMIN and the two login passwords, for the runner API's pg/setup and pg/copy. Turn off after the cutover."
  default     = false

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

variable "console_write_freeze" {
  type        = bool
  description = "The cutover's write freeze: the console reads but refuses every write (503, Retry-After), so D1 holds still for pg/copy. On only for the minutes of the cutover."
  default     = false
}

locals {
  pg_any = var.console_pg || var.console_pg_setup
}

# Register rows console-pg-app-login and console-pg-system-login
# (docs/secrets/register.toml). A new value: taint the resource, then the
# setup apply sets it in Postgres and Hyperdrive together.
resource "random_password" "console_pg" {
  for_each = local.pg_any ? toset(["app", "system"]) : toset([])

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
    user     = "console_${each.key}_login"
    password = random_password.console_pg[each.key].result
  }
  # Roles, billing and job pages must show fresh rows. V0 load is small.
  caching = { disabled = true }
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
      { type = "secret_text", name = "PG_APP_PASSWORD", text = random_password.console_pg["app"].result },
      { type = "secret_text", name = "PG_SYSTEM_PASSWORD", text = random_password.console_pg["system"].result },
    ] : [],
  )
}
