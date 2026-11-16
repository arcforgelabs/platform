# website: arcforge.au (arcforgelabs/website), the way tofu/docs-site serves
# docs.arcforge.au: GitHub Actions builds the site and uploads it to an R2
# bucket, and one Worker serves the bucket. The same Worker takes the two site
# forms (POST /trial, POST /enquiry) into a D1 database in Oceania. It
# replaces the Replit app (website prod_server.py and form_intake.py).

# The bucket, arcforge-website, is made by tofu/bootstrap: making a bucket
# needs an account-wide R2 right that no key of this stack may hold (README,
# Credentials). The upload key is minted on the gateway, as for docs-site.
locals {
  bucket = "arcforge-website"
}

resource "github_actions_secret" "r2_access_key_id" {
  repository  = var.website_repository
  secret_name = "WEBSITE_R2_ACCESS_KEY_ID"
  value       = var.upload_access_key_id
}

resource "github_actions_secret" "r2_secret_access_key" {
  repository  = var.website_repository
  secret_name = "WEBSITE_R2_SECRET_ACCESS_KEY"
  value       = var.upload_secret_access_key
}

# The S3 endpoint holds the account id; a secret, not a workflow line, so the
# repo can go public without it.
resource "github_actions_secret" "r2_endpoint" {
  repository  = var.website_repository
  secret_name = "WEBSITE_R2_ENDPOINT"
  value       = "https://${var.account_id}.r2.cloudflarestorage.com"
}

# Leads from the site forms. They are the only copy (no mail is sent), so the
# database is never destroyed by a plan. Oceania, near the visitors.
resource "cloudflare_d1_database" "leads" {
  account_id            = var.account_id
  name                  = "arcforge-website-leads"
  primary_location_hint = "oc"
  read_replication      = { mode = "disabled" }

  lifecycle {
    prevent_destroy = true
  }
}

resource "cloudflare_workers_script" "site" {
  account_id         = var.account_id
  script_name        = "arcforge-website"
  content_file       = "${path.module}/worker/site.mjs"
  content_sha256     = filesha256("${path.module}/worker/site.mjs")
  main_module        = "site.mjs"
  compatibility_date = "2026-11-01"

  bindings = [
    {
      type        = "r2_bucket"
      name        = "SITE_BUCKET"
      bucket_name = local.bucket
    },
    {
      type = "d1"
      name = "DB"
      id   = cloudflare_d1_database.leads.id
    },
  ]

  # Logs hold a tag and a row id for each lead, never its fields.
  observability = {
    enabled            = true
    head_sampling_rate = 1
  }

  # Cloudflare fills in the logs and traces blocks of observability when
  # logging is on, so each plan after the create wanted to remove them (Deploy
  # #1365, 0 add 1 change). The create sets observability; later plans leave
  # it as Cloudflare keeps it. To change it, remove this line for one apply.
  lifecycle {
    ignore_changes = [observability]
  }
}

data "cloudflare_zone" "site" {
  filter = {
    name = var.zone_name
  }
}

# Cloudflare makes the proxied DNS record and the certificate for each name.
resource "cloudflare_workers_custom_domain" "preview" {
  count = var.serve_preview ? 1 : 0

  account_id = var.account_id
  zone_id    = data.cloudflare_zone.site.zone_id
  hostname   = var.preview_hostname
  service    = cloudflare_workers_script.site.script_name
}

resource "cloudflare_workers_custom_domain" "apex" {
  count = var.serve_apex ? 1 : 0

  account_id = var.account_id
  zone_id    = data.cloudflare_zone.site.zone_id
  hostname   = var.zone_name
  service    = cloudflare_workers_script.site.script_name
}
