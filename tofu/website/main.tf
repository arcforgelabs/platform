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

  bindings = concat(
    [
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
      {
        type                = "send_email"
        name                = "EARLY_ACCESS"
        destination_address = "hello@arcforge.au"
      },
    ],
    # Marketing mail (README, Marketing mail). Each binding is added only when
    # its value is set, so the first apply keeps the Worker as it was.
    length(var.sendgrid_lists) > 0 ? [{ type = "plain_text", name = "SENDGRID_LISTS", text = jsonencode(var.sendgrid_lists) }] : [],
    length(var.sendgrid_sent) > 0 ? [{ type = "plain_text", name = "SENDGRID_SENT", text = jsonencode(var.sendgrid_sent) }] : [],
    var.sendgrid_webhook_key != "" ? [{ type = "plain_text", name = "SENDGRID_WEBHOOK_KEY", text = var.sendgrid_webhook_key }] : [],
    nonsensitive(var.sendgrid_api_key != "") ? [{ type = "secret_text", name = "SENDGRID_API_KEY", text = var.sendgrid_api_key }] : [],
  )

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

# ---- Marketing mail: Twilio SendGrid ----------------------------------------

# The copy job: new waiting-list rows to SendGrid lists, our stops to its
# global unsubscribe list. Only daily privacy cleanup runs without mail configuration.
resource "cloudflare_workers_cron_trigger" "sendgrid_sync" {
  account_id  = var.account_id
  script_name = cloudflare_workers_script.site.script_name
  schedules   = concat(nonsensitive(var.sendgrid_api_key != "") && length(var.sendgrid_lists) > 0 ? [{ cron = "*/15 * * * *" }] : [], [{ cron = "17 2 * * *" }])
}

# news.arcforge.au: the marketing sending name, apart from the sign-in mail
# name accounts.arcforge.au (Amazon SES, tofu/keycloak-host). SendGrid gives
# these records: CNAMEs for the DKIM keys s1 and s2, the return path and link
# branding, and the two records of the link branding's TLS certificate
# (Cloudflare for SaaS: an _acme-challenge CNAME and a _cf-custom-hostname TXT).
resource "cloudflare_dns_record" "sendgrid" {
  for_each = { for r in var.sendgrid_dns_records : r.name => r }

  zone_id = data.cloudflare_zone.site.zone_id
  name    = each.key
  type    = each.value.type
  content = each.value.type == "TXT" ? "\"${each.value.value}\"" : each.value.value
  proxied = false
  ttl     = 1
  comment = "Twilio SendGrid: marketing mail from news.arcforge.au (tofu/website)"
}

# The mail policy of the marketing name: quarantine a fake. Made with the
# SendGrid records, so the policy never names a sender that is not set up.
resource "cloudflare_dns_record" "news_dmarc" {
  count = length(var.sendgrid_dns_records) > 0 ? 1 : 0

  zone_id = data.cloudflare_zone.site.zone_id
  name    = "_dmarc.news.${var.zone_name}"
  type    = "TXT"
  content = "\"v=DMARC1; p=quarantine; adkim=r; aspf=r; rua=${local.dmarc_reports}\""
  ttl     = 1
  comment = "Mail policy of news.arcforge.au (tofu/website)"
}

# DMARC reports go to Valimail Monitor (free, picked by Samuel 17 Nov 2026),
# beside our own address on the root name. Its address is the same for every
# customer; vali.email authorises it for any domain
# (<domain>._report._dmarc.vali.email). A report address changes no policy.
locals {
  dmarc_reports = "mailto:dmarc_agg@vali.email"
}

# The mail policy of arcforge.au itself. It was made by hand before this
# stack; the import adopts it, keeps the policy and our own report address,
# and adds Valimail. Names under arcforge.au that have no policy of
# their own (all but accounts. and news.) fall back to this one.
data "cloudflare_dns_records" "root_dmarc" {
  zone_id = data.cloudflare_zone.site.zone_id
  type    = "TXT"
  name    = { exact = "_dmarc.${var.zone_name}" }
}

# Adopt the live record when there is one; with none, the plan makes it.
import {
  for_each = { for r in data.cloudflare_dns_records.root_dmarc.result : r.id => r }
  to       = cloudflare_dns_record.root_dmarc
  id       = "${data.cloudflare_zone.site.zone_id}/${each.key}"
}

resource "cloudflare_dns_record" "root_dmarc" {
  zone_id = data.cloudflare_zone.site.zone_id
  name    = "_dmarc.${var.zone_name}"
  type    = "TXT"
  content = "\"v=DMARC1; p=quarantine; rua=mailto:dmarc@${var.zone_name},${local.dmarc_reports}\""
  ttl     = 1
  comment = "Mail policy of arcforge.au (tofu/website)"

  lifecycle {
    prevent_destroy = true
  }
}
