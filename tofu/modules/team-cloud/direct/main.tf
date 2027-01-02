# One separately owned Access configuration for one verified generation.
# No host resources. Never apply against an empty/local production state.
terraform {
  required_version = "1.13.1"
  required_providers {
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "5.29.0"
    }
  }
}

variable "account_id" { type = string }
variable "google_idp" { type = string }
variable "operator" {
  type      = string
  sensitive = true
  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9._+-]{0,63}@arcforge[.]au$", var.operator))
    error_message = "Supply the existing named staff identity."
  }
}
variable "target" {
  type = object({
    host      = string
    ip        = string
    tunnel_id = string
    server_id = string
  })
  validation {
    condition = (
      can(regex("^prod-gw-[bc][0-9a-hjkmnp-tv-z]{5}-[0-9]{2}$", var.target.host)) &&
      can(cidrnetmask("${var.target.ip}/32")) &&
      alltrue([for id in [var.target.tunnel_id, var.target.server_id] : can(regex("^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$", id))])
    )
    error_message = "Expected a generation label, IPv4, tunnel UUID and Vultr instance UUID."
  }
}

# Require both the label and a distinct server tag. Labels alone need not be unique.
resource "cloudflare_zero_trust_access_application" "admin" {
  account_id       = var.account_id
  name             = "Attended SSH ${var.target.host}"
  type             = "infrastructure"
  session_duration = "15m"
  allowed_idps     = [var.google_idp]
  target_criteria = [{
    protocol = "SSH"
    port     = 2222
    include  = { target_attributes = { hostname = [var.target.host] } }
    require  = { tags = { instance = [var.target.server_id] } }
  }]
  policies = [{
    name       = "Named administrator"
    precedence = 1
    decision   = "allow"
    include    = [{ email = { email = var.operator } }]
    require    = [{ login_method = { id = var.google_idp } }]
    connection_rules = {
      ssh = { usernames = ["arcforge"], allow_email_alias = false }
    }
  }]
}

resource "cloudflare_zero_trust_access_infrastructure_target" "admin" {
  account_id = var.account_id
  hostname   = var.target.host
  ip         = { ipv4 = { ip_addr = var.target.ip } }
  tags       = { instance = var.target.server_id }
  depends_on = [cloudflare_zero_trust_access_application.admin]
}

# The account must already deny traffic outside Infrastructure Access.
# Route last on creation and withdraw first on removal.
resource "cloudflare_zero_trust_tunnel_cloudflared_route" "admin" {
  account_id = var.account_id
  network    = "${var.target.ip}/32"
  tunnel_id  = var.target.tunnel_id
  comment    = "Attended SSH ${var.target.host}"
  depends_on = [cloudflare_zero_trust_access_infrastructure_target.admin]
}
