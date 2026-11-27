# The console's own sign-in (platform#1927, Samuel 27 Nov 2026, option C).
#
#   person -> console Worker -> Keycloak (client console-signin, PKCE)
#          -> sealed session cookie, a Keycloak refresh every 5 minutes
#
# A Cloudflare Zero Trust seat is taken by an Access sign-in. With this on,
# the console Access app covers only the staff paths (/api/staff/*), so a
# customer who signs in to the console and has no box takes no seat. The
# box Access apps, WARP and the staff paths keep Access.
#
# Order (the runbook in README.md): apply tofu/keycloak first (the
# console-signin client), then turn this on in one console apply. Off: the
# Access app covers the whole console, as before, and the Worker checks the
# Access token on every path.
variable "console_signin" {
  type        = bool
  description = "The console Worker signs customers in at Keycloak itself; the console Access app covers only /api/staff. Needs the account routes (keycloak_issuer and the console-accounts secret) and tofu/keycloak's console-signin client."
  default     = false
}

locals {
  # A for over a tuple: the two objects differ in shape (checkout.tf).
  signin_bindings = [for b in [
    { type = "plain_text", name = "CONSOLE_SIGNIN", text = "on" },
    # Sign-in starts per address (ui/worker/signin.ts): 20 a minute.
    { type = "ratelimit", name = "AUTH_LIMITER", namespace_id = "1927", simple = { limit = 20, period = 60 } },
  ] : b if var.console_signin]
  # What the console Access app covers.
  console_access_path = var.console_signin ? "${var.hostname}/api/staff" : var.hostname
}
