# Plans the stack against fake providers: no credential, no network. Run
# from tofu/docs-site:
#   tofu init -backend=false && tofu test
# It proves what the stack asks for, not that the providers accept it.

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
  }
}

mock_provider "github" {}

variables {
  state_passphrase         = "test-passphrase-that-is-long-enough-000"
  upload_access_key_id     = "0123456789abcdef0123456789abcdef"
  upload_secret_access_key = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
}

run "bucket_worker_and_upload_key" {
  command = plan

  assert {
    condition     = cloudflare_r2_bucket.site.name == "arcforge-docs" && cloudflare_r2_bucket.site.location == "oc"
    error_message = "The site bucket is arcforge-docs, in Oceania."
  }

  assert {
    condition     = cloudflare_workers_script.router.bindings[0].type == "r2_bucket" && cloudflare_workers_script.router.bindings[0].name == "DOCS_BUCKET" && cloudflare_workers_script.router.bindings[0].bucket_name == "arcforge-docs"
    error_message = "The Worker reads the site bucket as DOCS_BUCKET, and nothing else."
  }

  assert {
    condition     = length(cloudflare_workers_script.router.bindings) == 1
    error_message = "The Worker has one binding only."
  }

  assert {
    condition     = github_actions_secret.r2_access_key_id.value == "0123456789abcdef0123456789abcdef"
    error_message = "The upload key id comes from the stack's input, not a token made here."
  }

  assert {
    condition     = alltrue([for r in [github_actions_secret.r2_access_key_id, github_actions_secret.r2_secret_access_key, github_actions_secret.r2_endpoint] : r.repository == "docs"])
    error_message = "The upload key goes to arcforgelabs/docs only."
  }

  assert {
    condition     = length(cloudflare_workers_custom_domain.docs) == 0
    error_message = "The docs address is not attached until serve_hostname is true."
  }
}

run "serve_the_docs_address" {
  command = plan

  variables {
    serve_hostname = true
  }

  assert {
    condition     = cloudflare_workers_custom_domain.docs[0].hostname == "docs.arcforge.au" && cloudflare_workers_custom_domain.docs[0].service == "arcforge-docs-router"
    error_message = "docs.arcforge.au goes to the router Worker."
  }

  assert {
    condition     = output.url == "https://docs.arcforge.au/"
    error_message = "The url output names the docs address."
  }
}
