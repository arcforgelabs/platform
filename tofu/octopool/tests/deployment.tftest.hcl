mock_provider "cloudflare" {}
variables {
  state_passphrase = "synthetic-state-key-at-least-32-characters"
}
run "closed_bootstrap" {
  command = plan
  assert {
    condition     = length(cloudflare_workers_custom_domain.octopool) == 0 && !cloudflare_workers_script_subdomain.octopool.enabled && !cloudflare_workers_script_subdomain.octopool.previews_enabled && length(cloudflare_workers_cron_trigger.octopool.schedules) == 0
    error_message = "Bootstrap has no public ingress, previews or unmigrated cron."
  }
  assert {
    condition     = cloudflare_d1_database.octopool.primary_location_hint == "wnam" && cloudflare_workers_script.octopool.migrations.new_sqlite_classes == tolist(["PoolCoordinator", "PolicyCoordinator", "BackendAdmission"])
    error_message = "The unchanged upstream SQLite DOs and D1 must share the wnam placement hint."
  }
  assert {
    condition     = length([for b in cloudflare_workers_script.octopool.bindings : b if b.name == "ACTIONS_LOGS" && b.bucket_name == "arcforge-octopool-actions-logs"]) == 1 && length([for b in cloudflare_workers_script.octopool.bindings : b if b.name == "ALLOWED_GITHUB_ORG" && b.text == "arcforgelabs"]) == 1
    error_message = "Use Arc Forge's log bucket and membership boundary."
  }
}
run "refuse_unmigrated_ingress" {
  command = plan
  variables { serve_hostname = true }
  expect_failures = [cloudflare_workers_script.octopool]
}
run "ready_ingress" {
  command = plan
  variables {
    serve_hostname  = true
    schema_ready    = true
    oauth_client_id = "arcforge-synthetic-client"
    worker_secrets = {
      OCTOPOOL_ADMIN_TOKEN       = "synthetic-admin"
      OCTOPOOL_GITHUB_ORG_TOKEN  = "synthetic-verifier"
      GITHUB_OAUTH_CLIENT_SECRET = "synthetic-oauth"
    }
  }
  assert {
    condition     = cloudflare_workers_custom_domain.octopool[0].hostname == "octopool.arcforge.au" && cloudflare_workers_cron_trigger.octopool.schedules[0].cron == "17 * * * *"
    error_message = "Activation uses the single-level Arc Forge host and upstream maintenance schedule."
  }
  assert {
    condition     = length([for b in cloudflare_workers_script.octopool.bindings : b if b.type == "secret_text"]) == 3
    error_message = "Credentials must be secret bindings."
  }
}
