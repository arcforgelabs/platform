# Plans the stack against a fake provider: no credential, no network. Run
# from tofu/crabbox-coordinator:
#   tofu init -backend=false && tofu test

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
  }
}

variables {
  state_passphrase = "test-passphrase-that-is-long-enough-000"
}

run "service_token_only" {
  command = plan

  assert {
    condition     = cloudflare_zero_trust_access_policy.cli.decision == "non_identity" && length(local.access_token_ids) == 3
    error_message = "Access lets in only the serve token and the default caller tokens (haven, x-forge-tests)."
  }

  assert {
    condition     = cloudflare_zero_trust_access_application.coordinator.domain == "crabbox.arcforge.au"
    error_message = "The Access app guards the coordinator address."
  }
}

run "no_worker_without_a_bundle" {
  command = plan

  variables {
    bundle_dir = ""
  }

  assert {
    condition     = length(cloudflare_workers_script.coordinator) == 0 && length(cloudflare_workers_custom_domain.coordinator) == 0
    error_message = "No Worker and no address until a checked bundle is given."
  }
}

run "stock_worker_from_the_bundle" {
  command = plan

  variables {
    serve_hostname = false
  }

  assert {
    condition     = cloudflare_workers_script.coordinator["coordinator"].migrations.new_sqlite_classes == tolist(["FleetDurableObject", "ServeRelayDurableObject"])
    error_message = "The upstream Durable Object classes are SQLite classes."
  }

  assert {
    condition     = toset([for b in cloudflare_workers_script.coordinator["coordinator"].bindings : b.name if b.type == "secret_text"]) == toset(["CRABBOX_SHARED_TOKEN", "CRABBOX_ADMIN_TOKEN", "CRABBOX_SESSION_SECRET"])
    error_message = "The tokens are secret bindings, never plain text."
  }

  assert {
    condition     = length([for b in cloudflare_workers_script.coordinator["coordinator"].bindings : b if b.type == "plain_text" && b.name == "CRABBOX_SERVE_ALLOWED_OWNERS" && b.text == "agents@arcforge.au"]) == 1
    error_message = "Serve is on for our one owner only."
  }

  assert {
    condition     = length([for b in cloudflare_workers_script.coordinator["coordinator"].bindings : b if startswith(b.name, "CRABBOX_GITHUB")]) == 0
    error_message = "No GitHub sign-in settings."
  }

  assert {
    condition     = cloudflare_workers_script_subdomain.coordinator["coordinator"].enabled == false
    error_message = "No workers.dev route: only the Access-guarded address."
  }

  assert {
    condition     = length(cloudflare_workers_custom_domain.coordinator) == 0
    error_message = "The address waits for serve_hostname."
  }
}

run "defaults_serve_the_address" {
  command = plan

  assert {
    condition     = length(cloudflare_workers_script.coordinator) == 1 && cloudflare_workers_custom_domain.coordinator["coordinator"].hostname == "crabbox.arcforge.au"
    error_message = "Main deploys the checked bundle at crabbox.arcforge.au."
  }
}

run "each_caller_has_its_own_access_token" {
  command = plan

  variables {
    callers = ["haven", "test-caller"]
  }

  assert {
    condition     = length(cloudflare_zero_trust_access_service_token.caller) == 2 && length(local.access_token_ids) == 3
    error_message = "Each caller needs its own service token, and the policy must let in each one and the serve agent's."
  }
}
