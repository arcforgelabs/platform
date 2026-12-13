variable "hostname" {
  type        = string
  description = "OS, Linode and tailnet host name."
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,62}$", var.hostname))
    error_message = "Use a lower-case host name without shell or path characters."
  }
}
variable "tags" {
  type        = list(string)
  description = "Linode classification tags."
}
variable "tailnet_tag" {
  type        = string
  description = "The caller's authorized join tag, already defined by the tailnet policy. Null: the host never installs Tailscale or joins the tailnet (customer Gateways)."
  default     = null
  validation {
    condition     = var.tailnet_tag == null || can(regex("^tag:[a-z][a-z0-9-]*$", var.tailnet_tag))
    error_message = "Use one tailnet tag."
  }
}

variable "tunnel_token" {
  type        = string
  description = "Cloudflare tunnel token, written root-only at first boot and used by cloudflared from then on. Required when tailnet_tag is null, because the tunnel is then the only way in."
  default     = null
  sensitive   = true
  validation {
    condition     = var.tunnel_token == null || (can(regex("^[A-Za-z0-9+/=_-]+$", var.tunnel_token)) && length(coalesce(var.tunnel_token, "")) >= 20)
    error_message = "The tunnel token has an unexpected shape."
  }
}
variable "gateway_ssh_public_key" {
  type        = string
  description = "The public half of the gateway's customers-deploy key, the only SSH key on the host. Not secret."
}

variable "region" {
  type        = string
  description = "Sydney."
  default     = "ap-southeast"
}

variable "instance_type" {
  type        = string
  description = "Linode 4GB (2 shared vCPU, 4 GB, 80 GB), US$24 a month, the reference build's size."
  default     = "g6-standard-2"
}

variable "image" {
  type        = string
  description = "Ubuntu 26.04 LTS, with cloud-init for the Metadata service."
  default     = "linode/ubuntu26.04"
}

variable "backups_enabled" {
  type        = bool
  description = "Enable Linode Backups. Disable only for an explicitly disposable host."
  default     = true
}

variable "verify_operator" {
  type        = bool
  description = "Require FIDO user verification on the bootstrap admin key and restrict access to instance metadata."
  default     = false
}

variable "tailscale_version" {
  type        = string
  description = "Tailscale package installed at first boot."
  default     = "1.104.4"
}
