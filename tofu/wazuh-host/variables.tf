variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/wazuh-host.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "label" {
  type        = string
  description = "Vultr label and tailnet host name. Agents connect to <label>.<tailnet_domain>."
  default     = "wazuh-1"
}

variable "tailnet_domain" {
  type        = string
  description = "MagicDNS suffix of the arcforge.au tailnet."
  default     = "tail652898.ts.net"
}

variable "region" {
  type        = string
  description = "Vultr Sydney."
  default     = "syd"
}

variable "plan" {
  type        = string
  description = "Vultr Regular Cloud Compute, 4 vCPU, 8 GB, 160 GB SSD, US$40 a month (26 Oct 2026). Wazuh all-in-one guide: 4 vCPU, 8 GB, 50 GB for 25 agents and 90 days; the disk is three times that for archives."
  default     = "vc2-4c-8gb"
}

variable "os_id" {
  type        = number
  description = "Ubuntu 24.04 LTS x64 (Vultr /v2/os, read 26 Oct 2026). Wazuh 4.14 supports it."
  default     = 2284
}

variable "tailscale_version" {
  type        = string
  description = "Tailscale package installed at first boot."
  default     = "1.104.1"
}

variable "wazuh_version" {
  type        = string
  description = "Wazuh all-in-one release. Keep in step with security_agent_wazuh_package in ansible/roles/security-agent/defaults/main.yml."
  default     = "4.14.9"
}

variable "wazuh_install_sha256" {
  type        = string
  description = "SHA-256 of https://packages.wazuh.com/4.14/wazuh-install.sh (read 26 Oct 2026, file dated 14 Oct 2026, wazuh_version=4.14.9). First boot stops if the file differs."
  default     = "20358b7dfc5b7fbb9b1ff62fec16a2922f6b553def99bf5aabdf6b3c3b4d9ddc"
}

variable "gateway_ssh_public_key" {
  type        = string
  description = "prod-forge-gateway's deploy key for this host (public). sshd accepts it on the tailnet only."
}
