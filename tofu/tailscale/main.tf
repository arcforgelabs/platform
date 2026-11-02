variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/tailscale.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

# The whole policy file. policy.hujson, beside this file, is the source of
# truth. The data source runs Tailscale tests during the plan. It uses the
# same policy bytes and only the credentials already present in the sandbox.
data "external" "policy_validation" {
  program = ["python3", "-I", "${path.module}/validate-policy.py"]
  query = {
    policy = file("${path.module}/policy.hujson")
  }
}

resource "tailscale_acl" "policy" {
  acl = file("${path.module}/policy.hujson")

  depends_on = [data.external.policy_validation]
}

# MagicDNS only: no global nameservers, search domains or split DNS.
resource "tailscale_dns_configuration" "tailnet" {
  magic_dns          = true
  override_local_dns = false
}

# Only the settings recorded here are managed. Unset attributes keep whatever
# the tailnet has, so regional routing is left alone.
resource "tailscale_tailnet_settings" "tailnet" {
  # A new device waits for an admin's approval. Keys that OpenTofu makes for
  # boxes are pre-authorised (`preauthorized = true`), so boxes still join with
  # no hand step (platform#194).
  devices_approval_on = true
  # The admin console cannot edit the policy file. Merge is the only way in.
  acls_externally_managed_on = true
  acls_external_link         = "https://github.com/arcforgelabs/platform/blob/main/tofu/tailscale/policy.hujson"
  # Network flow logs (Premium) are NOT managed here (platform#194, 26 Oct
  # 2026). The API refuses `networkFlowLoggingOn` for the OAuth client
  # ("calling actor does not have enough permissions"), like `httpsEnabled`
  # below. So an Owner turns them on in the admin console: Logs, Network flow
  # logs. Log streaming to the write-once R2 bucket is a separate stack
  # (platform#194, step 4).
  devices_auto_updates_on                     = true
  devices_key_duration_days                   = 180
  users_approval_on                           = true
  users_role_allowed_to_join_external_tailnet = "admin"
  posture_identity_collection_on              = false
  # HTTPS certificates are NOT managed here (platform#182, 26 Oct 2026). The
  # API refuses `httpsEnabled` for the OAuth client ("calling actor does not
  # have enough permissions"), and it still read false after an Owner turned
  # HTTPS on in the admin console. So an Owner sets it there: DNS, HTTPS
  # Certificates. It is on, for the staff Keycloak (WebAuthn needs a real
  # certificate on its tailnet name). Only a device that runs `tailscale cert`
  # gets one, and its name goes into the public Certificate Transparency
  # logs. Today that is prod-staff-keycloak alone. Ask before another does it.
}

# Adopt the live tailnet instead of creating over it. With the state moved
# from arcforgelabs/infrastructure (README.md, Move the state), these are
# no-ops. They stay so that a lost state can be rebuilt by import: the plan
# then shows 3 to import and nothing else.
import {
  to = tailscale_acl.policy
  id = "acl"
}

import {
  to = tailscale_dns_configuration.tailnet
  id = "dns_configuration"
}

import {
  to = tailscale_tailnet_settings.tailnet
  id = "tailnet_settings"
}
