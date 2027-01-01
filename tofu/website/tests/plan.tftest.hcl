# Plans the stack against fake providers: no credential, no network. Run
# from tofu/website:
#   tofu init -backend=false && tofu test
# It proves what the stack asks for, not that the providers accept it.

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
  }
  # No live mail policy here, so the plan makes it instead of adopting it
  # (a test cannot import).
  mock_data "cloudflare_dns_records" {
    defaults = { result = [] }
  }
  mock_resource "cloudflare_d1_database" {
    defaults = { id = "00000000-0000-4000-8000-000000000000" }
  }
}

mock_provider "github" {}

variables {
  state_passphrase         = "test-passphrase-that-is-long-enough-000"
  upload_access_key_id     = "0123456789abcdef0123456789abcdef"
  upload_secret_access_key = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
}

run "serves_arcforge_au_without_the_preview" {
  command = plan

  assert {
    condition     = anytrue([for b in cloudflare_workers_script.site.bindings : b.type == "send_email" && b.name == "EARLY_ACCESS" && b.destination_address == "hello@arcforge.au"])
    error_message = "Early access mail must go only to the Arc Forge inbox."
  }

  assert {
    condition = (
      cloudflare_workers_script.status.script_name == "arcforge-status" &&
      cloudflare_workers_script.status.main_module == "status.mjs" &&
      cloudflare_workers_custom_domain.status.hostname == "status.arcforge.au" &&
      cloudflare_workers_custom_domain.status.service == cloudflare_workers_script.status.script_name &&
      cloudflare_workers_custom_domain.status.zone_id == data.cloudflare_zone.site.zone_id
    )
    error_message = "Only the dedicated status Worker serves status.arcforge.au."
  }

  assert {
    condition     = cloudflare_d1_database.leads.name == "arcforge-website-leads" && cloudflare_d1_database.leads.primary_location_hint == "oc"
    error_message = "The lead database is in Oceania."
  }

  assert {
    condition     = length(cloudflare_workers_script.site.bindings) == 5 && contains([for b in cloudflare_workers_script.site.bindings : "${b.type}:${b.name}"], "plain_text:SENDGRID_LISTS") && contains([for b in cloudflare_workers_script.site.bindings : "${b.type}:${b.name}"], "plain_text:SENDGRID_WEBHOOK_KEY")
    error_message = "With no key in the test, the Worker has five bindings including the early access inbox, the site bucket, the lead database, and the SendGrid lists and webhook key from sendgrid.auto.tfvars."
  }

  assert {
    condition     = cloudflare_workers_script.site.bindings[0].type == "r2_bucket" && cloudflare_workers_script.site.bindings[0].name == "SITE_BUCKET" && cloudflare_workers_script.site.bindings[0].bucket_name == "arcforge-website"
    error_message = "The Worker reads the site bucket as SITE_BUCKET."
  }

  assert {
    condition     = cloudflare_workers_script.site.bindings[1].type == "d1" && cloudflare_workers_script.site.bindings[1].name == "DB"
    error_message = "The Worker writes leads to D1 as DB."
  }

  assert {
    condition     = alltrue([for r in [github_actions_secret.r2_access_key_id, github_actions_secret.r2_secret_access_key, github_actions_secret.r2_endpoint] : r.repository == "website"])
    error_message = "The upload key goes to arcforgelabs/website only."
  }

  assert {
    condition     = github_actions_secret.r2_access_key_id.value == "0123456789abcdef0123456789abcdef"
    error_message = "The upload key id comes from the stack's input, not a token made here."
  }

  assert {
    condition     = length(cloudflare_workers_custom_domain.preview) == 0 && output.preview_url == null
    error_message = "serve_preview = false takes next.arcforge.au off the Worker."
  }
  assert {
    condition     = cloudflare_workers_custom_domain.apex[0].hostname == "arcforge.au" && cloudflare_workers_custom_domain.apex[0].service == "arcforge-website" && output.url == "https://arcforge.au/"
    error_message = "arcforge.au goes to the site Worker (the address switch, Deploy #1365)."
  }

  assert {
    condition     = [for s in cloudflare_workers_cron_trigger.sendgrid_sync.schedules : s.cron] == ["17 2 * * *"]
    error_message = "Without a mail key, only daily privacy cleanup should run."
  }

  assert {
    condition = (
      length(cloudflare_dns_record.sendgrid) == 7 && length(cloudflare_dns_record.news_dmarc) == 1 &&
      cloudflare_dns_record.sendgrid["_cf-custom-hostname.url7962.news.arcforge.au"].type == "TXT" &&
      cloudflare_dns_record.sendgrid["_cf-custom-hostname.url7962.news.arcforge.au"].content == "\"1cf237bc-02bf-471f-8f65-a0368f3e2621\"" &&
      !cloudflare_dns_record.sendgrid["_cf-custom-hostname.url7962.news.arcforge.au"].proxied &&
      cloudflare_dns_record.sendgrid["s1._domainkey.news.arcforge.au"].type == "CNAME" &&
      !cloudflare_dns_record.sendgrid["s1._domainkey.news.arcforge.au"].proxied
    )
    error_message = "sendgrid.auto.tfvars gives the 7 SendGrid records (6 CNAME and 1 quoted TXT, none proxied) and the news DMARC record."
  }

  assert {
    condition     = cloudflare_dns_record.root_dmarc.name == "_dmarc.arcforge.au" && cloudflare_dns_record.root_dmarc.content == "\"v=DMARC1; p=quarantine; rua=mailto:dmarc@arcforge.au,mailto:dmarc_agg@vali.email\""
    error_message = "arcforge.au keeps p=quarantine and its own report address, and adds Valimail Monitor."
  }
}

run "sendgrid_set_up" {
  command = plan

  variables {
    sendgrid_api_key     = "SG.aaaaaaaaaaaaaaaaaaaaaa.bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    sendgrid_lists       = { personal = "00000000-0000-4000-8000-000000000001", news = "00000000-0000-4000-8000-000000000002" }
    sendgrid_webhook_key = "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE"
    sendgrid_dns_records = [
      { name = "s1._domainkey.news.arcforge.au", value = "s1.domainkey.u000.wl000.sendgrid.net" },
      { name = "em000.news.arcforge.au", value = "u000.wl000.sendgrid.net" },
    ]
  }

  assert {
    condition     = length(cloudflare_workers_script.site.bindings) == 6 && contains([for b in cloudflare_workers_script.site.bindings : "${b.type}:${b.name}"], "secret_text:SENDGRID_API_KEY")
    error_message = "The key is a Worker secret, beside the lists and the webhook key."
  }

  assert {
    condition     = cloudflare_workers_cron_trigger.sendgrid_sync.schedules[0].cron == "*/15 * * * *"
    error_message = "The copy job runs every 15 minutes."
  }

  assert {
    condition     = cloudflare_dns_record.sendgrid["em000.news.arcforge.au"].type == "CNAME" && !cloudflare_dns_record.sendgrid["em000.news.arcforge.au"].proxied && cloudflare_dns_record.news_dmarc[0].name == "_dmarc.news.arcforge.au"
    error_message = "news.arcforge.au gets the SendGrid CNAMEs, not proxied, and its own mail policy."
  }

  assert {
    condition     = cloudflare_dns_record.news_dmarc[0].content == "\"v=DMARC1; p=quarantine; adkim=r; aspf=r; rua=mailto:dmarc_agg@vali.email\""
    error_message = "news.arcforge.au keeps p=quarantine and sends its reports to Valimail Monitor."
  }
}

run "sendgrid_records_stay_under_news" {
  command = plan

  variables {
    sendgrid_dns_records = [{ name = "s1._domainkey.arcforge.au", value = "s1.domainkey.u000.wl000.sendgrid.net" }]
  }

  expect_failures = [var.sendgrid_dns_records]
}

run "sendgrid_txt_only_for_the_certificate" {
  command = plan

  variables {
    sendgrid_dns_records = [{ type = "TXT", name = "em000.news.arcforge.au", value = "v=spf1 include:example.com ~all" }]
  }

  expect_failures = [var.sendgrid_dns_records]
}

run "way_back" {
  command = plan

  variables {
    serve_apex = false
  }

  assert {
    condition     = length(cloudflare_workers_custom_domain.apex) == 0 && output.url == null
    error_message = "serve_apex = false takes arcforge.au off the Worker."
  }
}

run "preview_requires_explicit_opt_in" {
  command = plan

  variables {
    serve_preview = true
  }

  assert {
    condition     = cloudflare_workers_custom_domain.preview[0].hostname == "next.arcforge.au" && cloudflare_workers_custom_domain.preview[0].service == "arcforge-website"
    error_message = "next.arcforge.au goes to the site Worker."
  }
}

run "sure_outage_routes" {
  command = plan

  assert {
    condition = (
      !cloudflare_workers_script_subdomain.sure_outage.enabled &&
      !cloudflare_workers_script_subdomain.sure_outage.previews_enabled &&
      toset([for r in cloudflare_workers_route.sure_outage : r.pattern]) == toset([
        "https://money.arcforge.au/*", "https://personal-money.arcforge.au/*"
      ]) &&
      alltrue([for r in cloudflare_workers_route.sure_outage : r.script == cloudflare_workers_script.sure_outage.script_name])
    )
    error_message = "Keep the retry worker on just the two existing HTTPS hosts, with no preview endpoint."
  }
}
