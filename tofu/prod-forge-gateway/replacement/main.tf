# Independent root, NOT a module call to the live stack. Never initialize the
# parent root: it owns the old VPS in a different, existing R2 state.
terraform {
  required_version = "1.13.1"
  required_providers {
    linode = {
      source  = "linode/linode"
      version = "4.7.0"
    }
  }
  # Must be initialized with an absolute path in a new private task directory.
  backend "local" {}
  encryption {
    key_provider "pbkdf2" "state" {
      passphrase = var.state_passphrase
    }
    method "aes_gcm" "state" {
      keys = key_provider.pbkdf2.state
    }
    state {
      method   = method.aes_gcm.state
      enforced = true
    }
    plan {
      method   = method.aes_gcm.state
      enforced = true
    }
  }
}
provider "linode" {
  token = var.linode_token
}
variable "linode_token" {
  type      = string
  sensitive = true
}
variable "state_passphrase" {
  type      = string
  sensitive = true
  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "Use a NEW random state passphrase of at least 32 characters."
  }
}
variable "tailscale_authkey" {
  type      = string
  sensitive = true
  validation {
    condition     = can(regex("^tskey-auth-[A-Za-z0-9-]+$", var.tailscale_authkey))
    error_message = "Supply a single-use, preapproved tag:gateway auth key locally."
  }
}
variable "bootstrap_public_key" {
  type = string
  validation {
    condition     = can(regex("^ssh-ed25519 [A-Za-z0-9+/=]+( [^\n\r]+)?$", var.bootstrap_public_key))
    error_message = "Use a NEW temporary ed25519 public key, on one line."
  }
}
variable "source_commit" {
  type = string
  validation {
    condition     = can(regex("^[0-9a-f]{40}$", var.source_commit))
    error_message = "Name the full reviewed main commit."
  }
}
variable "deploy" {
  type = string
  validation {
    condition     = can(regex("^[A-Za-z0-9][A-Za-z0-9_.:/#-]{0,159}$", var.deploy))
    error_message = "The public Deploy identifier is required."
  }
}

variable "archive_sha256" {
  type = string
  validation {
    condition     = can(regex("^[0-9a-f]{64}$", var.archive_sha256))
    error_message = "Pin the git archive SHA-256 before creation."
  }
}
locals {
  label = "prod-forge-gateway-next"
}
resource "linode_firewall" "replacement" {
  label           = "${local.label}-fw"
  tags            = ["prod", "gateway", "platform"]
  inbound_policy  = "DROP"
  outbound_policy = "ACCEPT"
  lifecycle {
    prevent_destroy = true
  }
}
resource "linode_instance" "replacement" {
  label           = local.label
  region          = "ap-southeast"
  type            = "g6-standard-2"
  image           = "linode/ubuntu26.04"
  tags            = ["prod", "gateway", "platform"]
  authorized_keys = [trimspace(var.bootstrap_public_key)]
  backups_enabled = false
  firewall_id     = linode_firewall.replacement.id
  metadata {
    user_data = base64encode(templatefile("${path.module}/../cloud-init.yaml.tftpl", {
      hostname               = local.label
      tailscale_version      = "1.104.4"
      tailscale_apt_key_fpr  = "2596A99EAAB33821893C0A79458CA832957F5868" # gitleaks:allow
      authkey                = var.tailscale_authkey
      gateway_ssh_public_key = var.bootstrap_public_key
      first_install = {
        manifest = jsonencode({ source = var.source_commit, archive_sha256 = var.archive_sha256, deploy = var.deploy })
        script   = file("${path.module}/../../../scripts/gateway/replacement-first-install")
      }
    }))
  }
  lifecycle {
    prevent_destroy = true
    ignore_changes  = [metadata, authorized_keys]
  }
}
output "linode_id" {
  value = linode_instance.replacement.id
}
output "ipv4" {
  value = linode_instance.replacement.ipv4
}
