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
  description = "The caller's authorized join tag, already defined by the tailnet policy."
  validation {
    condition     = can(regex("^tag:[a-z][a-z0-9-]*$", var.tailnet_tag))
    error_message = "Use one tailnet tag."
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

variable "tailscale_version" {
  type        = string
  description = "Tailscale package installed at first boot."
  default     = "1.104.4"
}

