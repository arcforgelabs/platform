# Off-host backups: a nightly pg_dump of the Keycloak database, encrypted on
# the host with age before upload (ansible/roles/keycloak). The bucket is in
# Oceania, like the customer gateway buckets.
resource "cloudflare_r2_bucket" "backups" {
  account_id    = var.account_id
  name          = "${var.label}-backups"
  location      = "oc"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true
  }
}

data "cloudflare_account_api_token_permission_groups_list" "r2_write" {
  account_id = var.account_id
  name       = "Workers R2 Storage Bucket Item Write"
}

# A token for this bucket only. Its S3 key pair is the token id and the
# SHA-256 of the token value (Cloudflare R2, Authentication).
resource "cloudflare_account_token" "backups" {
  account_id = var.account_id
  name       = "${var.label}-backups"

  policies = [{
    effect            = "allow"
    permission_groups = [{ id = one(data.cloudflare_account_api_token_permission_groups_list.r2_write.result).id }]
    resources = jsonencode({
      "com.cloudflare.edge.r2.bucket.${var.account_id}_default_${cloudflare_r2_bucket.backups.name}" = "*"
    })
  }]
}
