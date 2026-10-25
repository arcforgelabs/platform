# Off-host backups. OpenClaw encrypts each archive before upload with the
# backup passphrase, which is made on the host and never leaves it except to
# Bitwarden.
resource "cloudflare_r2_bucket" "backups" {
  account_id    = var.account_id
  name          = "${var.name}-openclaw-backups"
  location      = "oc"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true
  }
}

# A token for this bucket only. Its S3 key pair is the token id and the
# SHA-256 of the token value (Cloudflare R2, Authentication).
resource "cloudflare_account_token" "backups" {
  account_id = var.account_id
  name       = "${var.name}-openclaw-backups"

  policies = [{
    effect            = "allow"
    permission_groups = [{ id = var.r2_write_permission_group_id }]
    resources = jsonencode({
      "com.cloudflare.edge.r2.bucket.${var.account_id}_default_${cloudflare_r2_bucket.backups.name}" = "*"
    })
  }]
}
