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

# SSH through the tunnel (platform#986). Empty: no SSH route (internal hosts,
# which the gateway reaches over the tailnet).
variable "ssh_hostname" {
  type    = string
  default = ""
  validation {
    condition     = var.ssh_hostname == "" || !contains([var.hostname, var.widget_hostname], var.ssh_hostname)
    error_message = "The SSH route needs its own hostname."
  }
}
# The shared Access service token that lets the gateway's build runs in.
variable "build_service_token_id" {
  type    = string
  default = ""
}
