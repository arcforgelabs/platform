# The door (step 2): a way into the live host for updates and
# repairs, with no rebuild. door-startup.sh runs at every boot and installs a
# timer that copies the instance metadata value "door-key" into a second
# authorized_keys file for root. So the door opens and closes with a plain
# `platform-tofu apply`, with no reboot (the first install needs one reboot).
#
#   open: a pull request sets door_until (UTC, at most 6 hours after the
#     plan). After `scripts/gcp/place-token apply` (identity@, YubiKey), one
#     `platform-tofu apply tofu/staff-keycloak-host <main commit>` puts prod-forge-gateway's
#     key in metadata with that OpenSSH expiry-time. Within a minute sshd
#     accepts it, on the tailnet only.
#   close: the key stops working at door_until by itself. A pull request then
#     sets door_until back to "" and a plain apply removes the key.
#
# Only a Compute API caller can write metadata, and only identity@ holds that
# right, through the one-hour token. Nothing on the host can call Google APIs.

variable "door_until" {
  type        = string
  description = "UTC time (RFC 3339, e.g. 2026-11-03T04:00:00Z) when the door closes, or \"\" for closed."
  default     = "2026-12-13T11:00:00Z"

  validation {
    condition     = var.door_until == "" || can(formatdate("YYYYMMDDhhmm", var.door_until))
    error_message = "door_until is \"\" or an RFC 3339 UTC time."
  }
}

locals {
  door_key = (
    var.door_until == ""
    ? ""
    : "expiry-time=\"${formatdate("YYYYMMDDhhmm", var.door_until)}Z\" ${var.gateway_ssh_public_key}"
  )
}
