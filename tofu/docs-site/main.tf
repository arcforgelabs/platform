# docs-site: the open core docs (arcforgelabs/docs) at docs.arcforge.au, the
# way upstream OpenClaw hosts docs.openclaw.ai (openclaw/docs CLOUDFLARE.md):
# GitHub Actions builds the site and uploads it to an R2 bucket, and a small
# Worker serves the bucket. No host of ours serves it (platform#152).

resource "cloudflare_r2_bucket" "site" {
  account_id    = var.account_id
  name          = "arcforge-docs"
  location      = "oc"
  storage_class = "Standard"
  # No prevent_destroy: the bucket holds only build output, and the next push
  # to arcforgelabs/docs uploads it all again.
}

data "cloudflare_account_api_token_permission_groups_list" "r2_write" {
  account_id = var.account_id
  name       = "Workers R2 Storage Bucket Item Write"
}

# The upload key for the docs repo's workflow: objects in this bucket only.
# It has no IP condition, unlike the tokens mint-token makes, because GitHub's
# hosted runners have no fixed address. Its S3 key pair is the token id and the
# SHA-256 of the token value (Cloudflare R2, Authentication).
resource "cloudflare_account_token" "upload" {
  account_id = var.account_id
  name       = "arcforge-docs-upload"

  policies = [{
    effect            = "allow"
    permission_groups = [{ id = one(data.cloudflare_account_api_token_permission_groups_list.r2_write.result).id }]
    resources = jsonencode({
      "com.cloudflare.edge.r2.bucket.${var.account_id}_default_${cloudflare_r2_bucket.site.name}" = "*"
    })
  }]
}

resource "github_actions_secret" "r2_access_key_id" {
  repository  = var.docs_repository
  secret_name = "DOCS_R2_ACCESS_KEY_ID"
  value       = cloudflare_account_token.upload.id
}

resource "github_actions_secret" "r2_secret_access_key" {
  repository  = var.docs_repository
  secret_name = "DOCS_R2_SECRET_ACCESS_KEY"
  value       = sha256(cloudflare_account_token.upload.value)
}

# The S3 endpoint holds the account id; the docs repo is public, so it is a
# secret there rather than a line in its workflow.
resource "github_actions_secret" "r2_endpoint" {
  repository  = var.docs_repository
  secret_name = "DOCS_R2_ENDPOINT"
  value       = "https://${var.account_id}.r2.cloudflarestorage.com"
}

resource "cloudflare_workers_script" "router" {
  account_id         = var.account_id
  script_name        = "arcforge-docs-router"
  content_file       = "${path.module}/worker/router.mjs"
  content_sha256     = filesha256("${path.module}/worker/router.mjs")
  main_module        = "router.mjs"
  compatibility_date = "2026-10-01"

  bindings = [{
    type        = "r2_bucket"
    name        = "DOCS_BUCKET"
    bucket_name = cloudflare_r2_bucket.site.name
  }]
}

data "cloudflare_zone" "site" {
  filter = {
    name = var.zone_name
  }
}

# Cloudflare makes the proxied DNS record and the certificate for the name.
resource "cloudflare_workers_custom_domain" "docs" {
  count = var.serve_hostname ? 1 : 0

  account_id = var.account_id
  zone_id    = data.cloudflare_zone.site.zone_id
  hostname   = var.hostname
  service    = cloudflare_workers_script.router.script_name
}
