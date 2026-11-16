# Plans the stack against fake providers: no credential, no network. Run
# from tofu/website:
#   tofu init -backend=false && tofu test
# It proves what the stack asks for, not that the providers accept it.

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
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

run "serves_the_test_address_and_arcforge_au" {
  command = plan

  assert {
    condition     = cloudflare_d1_database.leads.name == "arcforge-website-leads" && cloudflare_d1_database.leads.primary_location_hint == "oc"
    error_message = "The lead database is in Oceania."
  }

  assert {
    condition     = length(cloudflare_workers_script.site.bindings) == 2
    error_message = "The Worker has two bindings: the site bucket and the lead database."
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
    condition     = cloudflare_workers_custom_domain.preview[0].hostname == "next.arcforge.au" && cloudflare_workers_custom_domain.preview[0].service == "arcforge-website"
    error_message = "next.arcforge.au goes to the site Worker."
  }

  assert {
    condition     = cloudflare_workers_custom_domain.apex[0].hostname == "arcforge.au" && cloudflare_workers_custom_domain.apex[0].service == "arcforge-website" && output.url == "https://arcforge.au/"
    error_message = "arcforge.au goes to the site Worker (the address switch, Deploy #1365)."
  }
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

run "take_the_test_address_off" {
  command = plan

  variables {
    serve_preview = false
  }

  assert {
    condition     = length(cloudflare_workers_custom_domain.preview) == 0 && output.preview_url == null
    error_message = "serve_preview = false takes next.arcforge.au off the Worker."
  }
}
