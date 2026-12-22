# Dedicated #2059 restoration origin. No workstation or gateway SSH credential.
resource "tailscale_tailnet_key" "join" {
  lifecycle {
    precondition {
      condition     = local.delivery_valid
      error_message = "Delivery digest or size refused."
    }
    precondition {
      condition     = local.delivery_ready
      error_message = "Fresh recovery delivery required. Reconcile before a new plan."
    }
  }
  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = ["tag:writer-restore"]
  description         = "writer restore first boot"
  recreate_if_invalid = "never"
}

resource "linode_firewall" "restore" {
  lifecycle {
    precondition {
      condition     = local.delivery_valid
      error_message = "Delivery digest or size refused."
    }
    precondition {
      condition     = local.delivery_ready
      error_message = "Fresh recovery delivery required. Reconcile before a new plan."
    }
  }
  label           = "prod-writer-restore-fw"
  inbound_policy  = "DROP"
  outbound_policy = "ACCEPT"
}

resource "linode_instance" "restore" {
  label           = "prod-writer-restore"
  region          = "ap-southeast"
  type            = "g6-nanode-1"
  image           = "linode/ubuntu26.04"
  tags            = ["prod", "writer-restore", "platform"]
  firewall_id     = linode_firewall.restore.id
  backups_enabled = false
  swap_size       = 0
  # Linode image creation requires a public key. Private half discarded,
  # root locked and ssh disabled before joining the private network.
  authorized_keys = ["ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAINn2tauGC4/Uxg7nPcSPV0wyREbEmwzV67xhJlGwxYUZ discarded"]

  metadata {
    user_data = base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", local.recovery_inputs))
  }

  lifecycle {
    precondition {
      condition     = local.delivery_valid
      error_message = "Delivery digest or size refused."
    }
    precondition {
      condition     = local.delivery_ready
      error_message = "Fresh recovery delivery required. Reconcile before a new plan."
    }
    precondition {
      condition     = var.boot_ticket == null ? true : local.key_valid && length(base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", local.recovery_inputs))) <= 16000
      error_message = "Unsafe enrollment data or oversize metadata."
    }
    prevent_destroy = true
    ignore_changes  = [metadata, swap_size]
    precondition {
      condition     = terraform.workspace == "default"
      error_message = "Only one restore host is admitted."
    }
  }
}
