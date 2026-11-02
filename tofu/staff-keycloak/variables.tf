variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/staff-keycloak.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "fqdn" {
  type        = string
  description = "The host's tailnet name (tofu/staff-keycloak-host output fqdn). It is the WebAuthn relying party ID: registered YubiKeys are bound to it, so never change it."
  default     = "prod-staff-keycloak.tail652898.ts.net"
}

variable "staff" {
  type = map(object({
    email      = string
    first_name = string
    last_name  = string
  }))
  description = "People in realm staff, by Keycloak username. Each email must equal the person's Linode user email exactly: Linode matches the SAML Name ID to it."
}

variable "master_admins" {
  type = map(object({
    email      = string
    first_name = string
    last_name  = string
  }))
  description = "Master realm admins, by username. Admin is root of the platform. Each one signs in with a YubiKey passkey only."
}

variable "openbao_groups" {
  type        = map(set(string))
  description = "Staff usernames per OpenBao group (platform#220): staff-write puts keys, never reads them; staff-approve approves a read of a vendor parent key."
  default     = { staff-write = [], staff-approve = [] }

  validation {
    condition     = toset(keys(var.openbao_groups)) == toset(["staff-write", "staff-approve"])
    error_message = "Use exactly staff-write and staff-approve: the OpenBao policies have these names."
  }
}

variable "smtp" {
  type = object({
    host              = string
    port              = number
    from              = string
    from_display_name = string
    starttls          = bool
  })
  description = "Mail for enrolment links only (execute-actions email). Google Workspace SMTP relay, which accepts the host's address with no password, so no secret is in state."
  default = {
    host = "smtp-relay.gmail.com"
    port = 587
    # The same sender as customer sign-in mail (tofu/keycloak), which
    # non-technical staff recognise (Samuel, 2 Nov 2026).
    from              = "noreply@arcforge.au"
    from_display_name = "Arc Forge"
    starttls          = true
  }
}

variable "saml_session" {
  type = object({
    assertion_lifespan_seconds = number
    client_idle_seconds        = number
    client_max_seconds         = number
  })
  description = "Linode client lifetimes. Samuel may change them (handover, 26 Oct 2026)."
  default = {
    assertion_lifespan_seconds = 300
    client_idle_seconds        = 900
    client_max_seconds         = 3600
  }
}
