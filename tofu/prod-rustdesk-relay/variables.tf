variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "linode_token" {
  type        = string
  sensitive   = true
  description = "Linode API token. platform-tofu sets it from plan/ or apply/prod-rustdesk-relay.env on the gateway."
}

variable "tailscale_oauth_client" {
  type        = string
  sensitive   = true
  description = "Tailscale OAuth client secret (tskey-client-...). platform-tofu sets it from plan/ or apply/prod-rustdesk-relay.env on the gateway."
}

variable "operator_ssh_public_key" {
  type        = string
  description = "The operator public key, the only SSH key on the host. Not secret; TF_VAR_operator_ssh_public_key in the stack's env files."
}

variable "label" {
  type        = string
  description = "Linode label and tailnet host name."
  default     = "prod-rustdesk-relay"
}

variable "hostname" {
  type        = string
  description = "The public name that RustDesk clients use for the ID server and the relay."
  default     = "rustdesk.arcforge.au"
}

variable "zone_name" {
  type        = string
  description = "The Cloudflare zone that holds var.hostname."
  default     = "arcforge.au"
}

variable "region" {
  type        = string
  description = "Sydney."
  default     = "ap-southeast"
}

variable "instance_type" {
  type        = string
  description = "Nanode 1 GB, about US$5 a month (Samuel, 25 Oct 2026)."
  default     = "g6-nanode-1"
}

variable "image" {
  type        = string
  description = "Ubuntu 24.04 LTS, with cloud-init for the Metadata service (platform#148)."
  default     = "linode/ubuntu24.04"
}

variable "tailscale_version" {
  type        = string
  description = "Tailscale package installed at first boot."
  default     = "1.104.1"
}

variable "rustdesk_server" {
  type = object({
    version     = string
    hbbs_sha256 = string
    hbbr_sha256 = string
  })
  description = "rustdesk-server release installed at first boot. The sha256 values are of the amd64 .deb files on the GitHub release."
  default = {
    # Read from github.com/rustdesk/rustdesk-server/releases/download/1.1.16 on 2026-10-25.
    version     = "1.1.16"
    hbbs_sha256 = "7d007f6cc9392b94d3b2d545b288299c1cabced9aeee20e1319cf703fc4a2904"
    hbbr_sha256 = "e829f6ed12a5c3d2cede949bffff1821593f7da4df4f32fb483ea4c7440ed360"
  }
}
