# Off-host backups. OpenClaw encrypts each archive before upload with the
# backup passphrase, which is made on the host and never leaves it except to
# Bitwarden.
resource "cloudflare_r2_bucket" "backups" {
  account_id    = var.account_id
  name          = "${var.client_id}-gw-backups"
  location      = "oc"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true
  }
}

# No key is made here. Cloudflare never lets a token minted by another token
# hold Account API Tokens Write, and the stack's apply token is minted from
# the master (tofu/docs-site, Upload key). So mint-token makes the bucket's
# key on the gateway after the apply (tofu/customers README, Backup key).
