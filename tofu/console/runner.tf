# The console runner API (ui/worker/runner.ts). The order
# runner on prod-forge-gateway calls out to /api/runner/* with one Access
# service token; the gateway takes no inbound call. The path has its own
# Access app, more specific than the console app, so a person's sign-in never
# opens it and the token never opens a person's route. The Worker checks
# this app's audience and the token's client ID itself.
#
# Off until order_runner_api is true. The apply key needs Access Service
# Tokens Write first (README, Credentials), and the API answers 404 until
# the Worker also has its D1 order table (CHECKOUT_DB).

variable "order_runner_api" {
  type        = bool
  description = "Make the runner API's Access app and service token, and give the Worker their two values."
  default     = true
}

locals {
  runner = var.order_runner_api ? 1 : 0
}

# One year, renewed by the register row order-runner-api-service-token.
resource "cloudflare_zero_trust_access_service_token" "order_runner" {
  count = local.runner

  account_id = var.account_id
  name       = "Order runner to the Platform console runner API"
  duration   = "8760h"
}

resource "cloudflare_zero_trust_access_policy" "order_runner" {
  count = local.runner

  account_id = var.account_id
  name       = "Platform console runner API: order runner service token only"
  decision   = "non_identity"
  include    = [{ service_token = { token_id = cloudflare_zero_trust_access_service_token.order_runner[0].id } }]
}

resource "cloudflare_zero_trust_access_application" "order_runner" {
  count = local.runner

  account_id = var.account_id
  type       = "self_hosted"
  name       = "Platform console runner API"
  domain     = "${var.hostname}/api/runner"
  destinations = [{
    type = "public"
    uri  = "${var.hostname}/api/runner"
  }]

  app_launcher_visible = false
  session_duration     = "1h"

  policies = [
    { id = cloudflare_zero_trust_access_policy.order_runner[0].id, precedence = 1 },
  ]
}

# Separate service and audience. Only the preview Worker handler accepts it.
variable "staff_preview_api" {
  type        = bool
  description = "Create the dedicated GET-only Staff request lookup service."
  default     = false
}

locals {
  staff_preview = var.order_runner_api && var.staff_preview_api ? 1 : 0
}

resource "cloudflare_zero_trust_access_service_token" "staff_preview" {
  count = local.staff_preview

  account_id = var.account_id
  name       = "Staff preview to the Platform console lookup"
  duration   = "8760h"
}

resource "cloudflare_zero_trust_access_policy" "staff_preview" {
  count = local.staff_preview

  account_id = var.account_id
  name       = "Staff preview lookup service only"
  decision   = "non_identity"
  include    = [{ service_token = { token_id = cloudflare_zero_trust_access_service_token.staff_preview[0].id } }]
}

resource "cloudflare_zero_trust_access_application" "staff_preview" {
  count = local.staff_preview

  account_id = var.account_id
  type       = "self_hosted"
  name       = "Platform Staff preview lookup"
  domain     = "${var.hostname}/api/runner/staff-preview"
  destinations = [{
    type = "public"
    uri  = "${var.hostname}/api/runner/staff-preview"
  }]

  app_launcher_visible = false
  session_duration     = "1h"

  policies = [
    { id = cloudflare_zero_trust_access_policy.staff_preview[0].id, precedence = 1 },
  ]
}

locals {
  preview_bindings = local.staff_preview == 1 ? [
    { type = "plain_text", name = "STAFF_PREVIEW_ACCESS_AUD", text = cloudflare_zero_trust_access_application.staff_preview[0].aud },
    { type = "secret_text", name = "STAFF_PREVIEW_CLIENT_ID", text = cloudflare_zero_trust_access_service_token.staff_preview[0].client_id },
  ] : []
  runner_bindings = var.order_runner_api ? [
    { type = "plain_text", name = "RUNNER_ACCESS_AUD", text = cloudflare_zero_trust_access_application.order_runner[0].aud },
    { type = "secret_text", name = "RUNNER_CLIENT_ID", text = cloudflare_zero_trust_access_service_token.order_runner[0].client_id },
  ] : []
}

# The runner's two headers. `sudo -n platform-console runner-token main`
# reads them as root and places them on the gateway as
# order-runner/runner-api-token.json (platform-order-runner
# RUNNER_API_TOKEN); they are never printed.
output "order_runner_api_token" {
  description = "client_id and client_secret of the order runner's Access service token, or null."
  sensitive   = true
  value = var.order_runner_api ? {
    client_id     = cloudflare_zero_trust_access_service_token.order_runner[0].client_id
    client_secret = cloudflare_zero_trust_access_service_token.order_runner[0].client_secret
  } : null
}

# Transfer only this pair to the Staff plan profile using the approved private placement job.
output "staff_preview_api_token" {
  description = "Dedicated read-only Staff preview service pair."
  sensitive   = true
  value = local.staff_preview == 1 ? {
    client_id     = cloudflare_zero_trust_access_service_token.staff_preview[0].client_id
    client_secret = cloudflare_zero_trust_access_service_token.staff_preview[0].client_secret
  } : null
}
