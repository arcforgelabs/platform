# Explicit edge identity; host placement and customer IDs belong to callers.
variable "name" {
  type = string
}
variable "hostname" {
  type = string
}
variable "widget_hostname" {
  type = string
  validation {
    condition     = var.widget_hostname != var.hostname
    error_message = "The widget renderer must use a separate hostname outside the Access application."
  }
}
variable "retain_tunnel_secret" {
  description = "New internal tunnels only: retain a connector secret in encrypted state so refreshed plans need Tunnel Read, not token-endpoint Write. Never enable on an existing tunnel."
  type        = bool
  default     = false
}

variable "tunnel_name" {
  type = string
}
variable "backup_bucket" {
  type = string
}
variable "dns_comment" {
  type = string
}
variable "support_group_id" {
  type = string
}
variable "account_id" {
  type = string
}
variable "zone_id" {
  type = string
}
variable "team_name" {
  type = string
}
variable "identity_provider_id" {
  type = string
}
variable "staff_email_domain" {
  type    = string
  default = ""
}
variable "staff_emails" {
  type    = list(string)
  default = []
}
