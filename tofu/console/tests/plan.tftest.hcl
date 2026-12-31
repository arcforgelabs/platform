# Plans the stack against a fake provider: no credential, no network. Run
# from tofu/console:
#   tofu init -backend=false && tofu test

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
  }
  mock_data "cloudflare_zero_trust_access_identity_providers" {
    defaults = {
      result = [
        { id = "idp-otp", type = "onetimepin", name = "One-time PIN", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-arcforge", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-step-up", type = "oidc", name = "Arc Forge step-up", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
      ]
    }
  }
}

# Every switch is off here, whatever its default is: each run turns on what
# it tests. tests/live.tftest.hcl plans the defaults, as the gateway does.
variables {
  state_passphrase = "test-passphrase-that-is-long-enough-000"
  customers_dir    = "tests/fixtures/customers"
  order_db         = false
  order_db_bound   = false
  order_runner_api = false
  checkout_open    = false
  credits          = false
  box_exports      = false
  # No Worker and no address, as before the first deployment.
  console_bundle_dir = ""
  serve_hostname     = false
}

run "console_behind_arc_forge_sign_in" {
  command = plan

  assert {
    condition     = cloudflare_zero_trust_access_application.console.domain == "platform.arcforge.au" && cloudflare_zero_trust_access_application.console.allowed_idps == toset(["idp-arcforge"]) && cloudflare_zero_trust_access_application.console.auto_redirect_to_identity
    error_message = "The console signs in only through Arc Forge sign-in, with no chooser."
  }

  assert {
    condition     = length(cloudflare_zero_trust_access_policy.signed_in.include) == 1 && alltrue([for r in cloudflare_zero_trust_access_policy.signed_in.include : r.login_method.id == "idp-arcforge"])
    error_message = "The console lets in only people who signed in through Arc Forge sign-in."
  }
}

run "claw_list_from_customer_files" {
  command = plan

  assert {
    condition     = var.staff_account_id == one(regexall("(?m)^ *internal_account_id *= *\"(c[0-9a-hjkmnp-tv-z]{5})\" *$", file("../keycloak/internal.tf")))[0]
    error_message = "The default staff account must match the organization Keycloak creates."
  }

  assert {
    condition = jsondecode(cloudflare_workers_kv.claws.value) == [
      { name = "acme", label = "Acme", hostname = "acme.arcforge.space", account = "acme", groups = ["claw:acme"] },
      { name = "b23456", label = "Acme sales", hostname = "b23456.arcforge.space", account = "acme", groups = ["claw:b23456"] },
      { name = "beta", label = "Beta", hostname = "beta.arcforge.space", emails = ["ann@beta.example"], email_domains = [], groups = ["claw:beta"] },
      { name = "bvmb6e", label = "team.arcforge.space", hostname = "team.arcforge.space", groups = ["claw:bvmb6e"], account = var.staff_account_id },
    ]
    error_message = "The claw list holds one record per box: name, address, group, and the account or the staff."
  }

  assert {
    condition     = cloudflare_workers_kv.claws.key_name == "claws" && !strcontains(cloudflare_workers_kv.claws.value, "support@example.com")
    error_message = "Key claws; Arc Forge support addresses stay out of the list."
  }
}

run "no_worker_without_a_bundle" {
  command = plan

  assert {
    condition     = length(cloudflare_workers_script.console) == 0 && length(cloudflare_workers_custom_domain.console) == 0
    error_message = "No Worker and no address until a checked bundle is given."
  }
}

run "worker_from_the_bundle" {
  command = plan

  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    console_pg_setup   = false
  }

  assert {
    condition     = cloudflare_workers_script.console["console"].script_name == "arcforge-console" && cloudflare_workers_script.console["console"].assets.directory == "tests/fixtures/bundle/dist"
    error_message = "The Worker is arcforge-console with the bundle's static assets."
  }

  assert {
    condition     = cloudflare_workers_script.console["console"].compatibility_flags == toset(["nodejs_compat"])
    error_message = "The Worker runs with nodejs_compat: the bundle imports node:buffer and node:stream (postgres.js)."
  }

  assert {
    condition     = toset([for b in cloudflare_workers_script.console["console"].bindings : b.name]) == toset(["ASSETS", "CLAWS", "ACCESS_TEAM_DOMAIN", "ACCESS_AUD", "ACCOUNTS_URL", "SENTRY_DSN", "CONSOLE_ORIGIN", "STEP_UP_AUD"])
    error_message = "The Worker gets its static assets, the claw list, the two Access values and the account page address, the error-report address and origin, the staff step-up audience, and nothing else: no secret in v1."
  }

  assert {
    condition     = length(cloudflare_workers_custom_domain.console) == 0
    error_message = "The address waits for serve_hostname."
  }
}

run "serve_the_console_address" {
  command = plan

  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    serve_hostname     = true
  }

  assert {
    condition     = cloudflare_workers_custom_domain.console["console"].hostname == "platform.arcforge.au"
    error_message = "The Worker serves platform.arcforge.au."
  }
}

# The release that bundle/RELEASE names (scripts/console/check-bundle.sh
# proves the files are that release).
run "worker_from_the_real_release" {
  command = plan

  variables {
    console_bundle_dir = "bundle"
  }

  assert {
    condition     = cloudflare_workers_script.console["console"].content_sha256 == filesha256("bundle/dist-worker/index.js") && fileexists("bundle/dist/index.html")
    error_message = "The Worker runs the release's own Worker code and serves its pages."
  }
}

run "account_routes_only_with_every_value" {
  command = plan

  variables {
    console_bundle_dir     = "tests/fixtures/bundle"
    keycloak_admin_origin  = "https://accounts-admin.arcforge.au"
    keycloak_client_secret = "test-client-secret"
  }

  assert {
    condition     = !contains([for b in cloudflare_workers_script.console["console"].bindings : b.name], "KEYCLOAK_ADMIN_ORIGIN")
    error_message = "Half the values: no account bindings at all."
  }
}

run "no_account_routes_without_the_audit_log" {
  command = plan

  variables {
    console_bundle_dir            = "tests/fixtures/bundle"
    keycloak_admin_origin         = "https://accounts-admin.arcforge.au"
    keycloak_client_secret        = "test-client-secret"
    keycloak_access_client_id     = "test-id.access"
    keycloak_access_client_secret = "test-access-secret"
  }

  assert {
    condition     = !contains([for b in cloudflare_workers_script.console["console"].bindings : b.name], "KEYCLOAK_ADMIN_ORIGIN")
    error_message = "Every account value but no bound order database: no account bindings, so no account write runs without its audit log."
  }
}

run "account_routes_with_their_bindings" {
  command = plan

  variables {
    order_db                      = true
    order_db_bound                = true
    console_bundle_dir            = "tests/fixtures/bundle"
    keycloak_admin_origin         = "https://accounts-admin.arcforge.au"
    keycloak_client_secret        = "test-client-secret"
    keycloak_access_client_id     = "test-id.access"
    keycloak_access_client_secret = "test-access-secret"
    console_pg_setup              = false
  }

  assert {
    condition     = toset([for b in cloudflare_workers_script.console["console"].bindings : b.name if b.type == "secret_text"]) == toset(["KEYCLOAK_CLIENT_SECRET", "KEYCLOAK_ACCESS_CLIENT_ID", "KEYCLOAK_ACCESS_CLIENT_SECRET"])
    error_message = "The three keys go to the Worker as secrets, never as plain text."
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "CONSOLE_ORIGIN"]) == "https://platform.arcforge.au" && one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "KEYCLOAK_CLIENT_ID"]) == "console-accounts"
    error_message = "Writes must come from the console address; the key is console-accounts."
  }
}

run "self_hosted_pilot_has_only_a_private_origin" {
  command = plan

  variables {
    order_db                      = true
    order_db_bound                = true
    console_bundle_dir            = "tests/fixtures/bundle"
    keycloak_admin_origin         = "https://accounts-admin.arcforge.au"
    keycloak_client_secret        = "synthetic"
    keycloak_access_client_id     = "synthetic"
    keycloak_access_client_secret = "synthetic"
    console_pg_setup              = false
    harbor_owner                  = "target@example.test"
    local_gateways = {
      "e4dcd7ca-3b9a-469b-a280-791ab85e9c3b" = { account = "cabcde", owner = "owner@example.test" }
    }
    self_hosted_pilot = {
      account = "cabcde"
      id      = "d4dcd7ca-3b9a-469b-a280-791ab85e9c3b"
      owner   = "owner@example.test"
    }
  }

  assert {
    condition = (
      length(cloudflare_zero_trust_tunnel_cloudflared.self_hosted) == 3 &&
      local.additional_gateways["1fb31776-d9cc-4809-ba62-67d0c75da2ab"].account == "cmanat" &&
      one([for binding in cloudflare_workers_script.console["console"].bindings : binding.type if binding.name == "SELF_HOSTED_ORIGIN_1fb31776d9cc4809ba6267d0c75da2ab"]) == "vpc_service" &&
      one([for binding in cloudflare_workers_script.console["console"].bindings : binding.type if binding.name == "SELF_HOSTED_ORIGIN_e4dcd7ca3b9a469ba280791ab85e9c3b"]) == "vpc_service" &&
      endswith(cloudflare_zero_trust_access_application.self_hosted_report["e4dcd7ca-3b9a-469b-a280-791ab85e9c3b"].domain, "/report/e4dcd7ca-3b9a-469b-a280-791ab85e9c3b")
    )
    error_message = "Each additional Gateway needs a separate private origin and report application."
  }

  assert {
    condition = (
      cloudflare_connectivity_directory_service.self_hosted["pilot"].host.ipv4 == "127.0.0.1" &&
      cloudflare_connectivity_directory_service.self_hosted["pilot"].http_port == 18789 &&
      one(cloudflare_zero_trust_tunnel_cloudflared_config.self_hosted["pilot"].config.ingress).service == "http_status:404" &&
      one([for binding in cloudflare_workers_script.console["console"].bindings : binding.type if binding.name == "SELF_HOSTED_ORIGIN"]) == "vpc_service"
    )
    error_message = "The Worker reaches only the pilot's private loopback origin; the tunnel has no public ingress."
  }

  assert {
    condition = (
      cloudflare_workers_custom_domain.self_hosted["pilot"].hostname == "d4dcd7ca-3b9a-469b-a280-791ab85e9c3b-local.arcforge.space" &&
      cloudflare_zero_trust_access_application.self_hosted_owner["pilot"].domain == cloudflare_workers_custom_domain.self_hosted["pilot"].hostname &&
      one(cloudflare_zero_trust_access_policy.self_hosted_owner["pilot"].include).email.email == "owner@example.test" &&
      cloudflare_zero_trust_access_policy.self_hosted_report["pilot"].decision == "non_identity"
    )
    error_message = "The public Worker hostname is Owner-only and the report uses a separate machine policy."
  }
}

run "staff_account_only_with_the_account_routes" {
  command = plan
  variables {
    order_db                      = true
    order_db_bound                = true
    console_bundle_dir            = "tests/fixtures/bundle"
    keycloak_admin_origin         = "https://accounts-admin.arcforge.au"
    keycloak_client_secret        = "synthetic"
    keycloak_access_client_id     = "synthetic"
    keycloak_access_client_secret = "synthetic"
    staff_account_id              = "c2t2pv"
  }
  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "STAFF_ACCOUNT_ID"]) == "c2t2pv"
    error_message = "The Worker learns the Arc Forge account ID from staff_account_id."
  }
}

run "staff_account_is_an_account_id" {
  command = plan
  variables { staff_account_id = "arcforge" }
  expect_failures = [var.staff_account_id]
}

run "no_internal_boxes_without_the_arc_forge_account" {
  command = plan
  variables { staff_account_id = "" }

  assert {
    condition     = !strcontains(cloudflare_workers_kv.claws.value, "bvmb6e") && !strcontains(cloudflare_workers_kv.claws.value, "team.arcforge.space")
    error_message = "With no Arc Forge account, the console lists none of our own boxes."
  }
}

run "no_runner_api_when_off" {
  command = plan
  variables { console_bundle_dir = "tests/fixtures/bundle" }

  assert {
    condition     = length(cloudflare_zero_trust_access_application.order_runner) == 0 && length(cloudflare_zero_trust_access_service_token.order_runner) == 0 && !contains([for b in cloudflare_workers_script.console["console"].bindings : b.name], "RUNNER_ACCESS_AUD")
    error_message = "The runner API has no Access app, token or Worker value until order_runner_api is true."
  }
}

run "runner_api_behind_its_own_service_token" {
  command = plan
  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    order_runner_api   = true
  }

  assert {
    condition     = cloudflare_zero_trust_access_application.order_runner[0].domain == "platform.arcforge.au/api/runner" && length(cloudflare_zero_trust_access_application.order_runner[0].policies) == 1
    error_message = "The runner API is its own Access app on the console's /api/runner path, with one policy."
  }

  assert {
    condition     = cloudflare_zero_trust_access_policy.order_runner[0].decision == "non_identity" && length(cloudflare_zero_trust_access_policy.order_runner[0].include) == 1
    error_message = "Only the runner's service token opens the runner API: no person, no other rule."
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.type if b.name == "RUNNER_CLIENT_ID"]) == "secret_text" && contains([for b in cloudflare_workers_script.console["console"].bindings : b.name], "RUNNER_ACCESS_AUD")
    error_message = "The Worker gets the runner app's audience and the token's client ID, the ID as a secret."
  }
  assert {
    condition     = length(cloudflare_zero_trust_access_application.staff_preview) == 0 && length(cloudflare_zero_trust_access_service_token.staff_preview) == 0 && !contains([for b in cloudflare_workers_script.console["console"].bindings : b.name], "STAFF_PREVIEW_CLIENT_ID")
    error_message = "Preview stays disabled by default."
  }
}

run "staff_preview_is_a_separate_service" {
  command = plan
  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    order_runner_api   = true
    staff_preview_api  = true
  }

  assert {
    condition     = cloudflare_zero_trust_access_application.staff_preview[0].domain == "platform.arcforge.au/api/runner/staff-preview" && length(cloudflare_zero_trust_access_application.staff_preview[0].policies) == 1
    error_message = "Only the dedicated preview service may access its exact subtree."
  }
  assert {
    condition     = cloudflare_zero_trust_access_policy.staff_preview[0].decision == "non_identity" && length(cloudflare_zero_trust_access_policy.staff_preview[0].include) == 1 && length(cloudflare_zero_trust_access_policy.order_runner[0].include) == 1
    error_message = "The preview service cannot join the order runner policy."
  }
  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.type if b.name == "STAFF_PREVIEW_CLIENT_ID"]) == "secret_text" && contains([for b in cloudflare_workers_script.console["console"].bindings : b.name], "STAFF_PREVIEW_ACCESS_AUD")
    error_message = "The Worker needs a separate audience and preview client ID."
  }
}

run "no_order_database_when_off" {
  command = plan
  variables {
    console_bundle_dir = "tests/fixtures/bundle"
  }

  assert {
    condition     = length(cloudflare_d1_database.orders) == 0 && output.order_database_id == null && !contains([for b in cloudflare_workers_script.console["console"].bindings : b.name], "CHECKOUT_DB")
    error_message = "No order database and no CHECKOUT_DB binding until order_db is true."
  }
}

run "order_database_made_but_not_bound" {
  command = plan
  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    order_db           = true
  }

  assert {
    condition     = cloudflare_d1_database.orders[0].name == "arcforge-console-orders" && cloudflare_d1_database.orders[0].primary_location_hint == "oc"
    error_message = "order_db makes the order database in Oceania."
  }

  assert {
    condition     = !contains([for b in cloudflare_workers_script.console["console"].bindings : b.name], "CHECKOUT_DB")
    error_message = "The Worker gets no CHECKOUT_DB until the migrations are in and order_db_bound is true."
  }
}

run "order_database_bound_after_migrations" {
  command = plan
  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    order_db           = true
    order_db_bound     = true
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.type if b.name == "CHECKOUT_DB"]) == "d1"
    error_message = "order_db_bound gives the Worker the order database as the D1 binding CHECKOUT_DB."
  }
}

run "no_binding_without_a_database" {
  command = plan
  variables {
    order_db_bound = true
  }
  expect_failures = [var.order_db_bound]
}

run "no_public_checkout_when_off" {
  command = plan
  variables {
    console_bundle_dir = "tests/fixtures/bundle"
  }

  assert {
    condition     = length(cloudflare_zero_trust_access_application.checkout_public) == 0 && length(cloudflare_turnstile_widget.checkout) == 0 && !contains([for b in cloudflare_workers_script.console["console"].bindings : b.name], "STRIPE_SECRET_KEY") && cloudflare_workers_script.console["console"].assets.config.run_worker_first == ["/*"]
    error_message = "No public path, Turnstile widget or Stripe value until checkout_open is true."
  }
}

run "isolated_test_order" {
  command = plan
  variables {
    console_bundle_dir     = "tests/fixtures/bundle"
    order_db               = true
    order_db_bound         = true
    checkout_open          = true
    checkout_price_ids     = { personal = "price_live" }
    stripe_secret_key      = "rk_live_fixture"
    stripe_webhook_secret  = "whsec_fixture"
    sandbox_checkout_key   = "rk_test_${format("%024d", 1)}"
    sandbox_webhook_secret = "whsec_${format("%024d", 2)}"
    sandbox_order = {
      order   = "11111111-1111-4111-8111-111111111111"
      account = "c0test"
      buyer   = format("%064d", 3)
      price   = "price_test"
    }
  }
  assert {
    condition     = length([for b in cloudflare_workers_script.console["console"].bindings : b.name if b.type == "secret_text" && contains(["SANDBOX_WEBHOOK_SECRET", "SANDBOX_CHECKOUT_KEY", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET"], b.name)]) == 4
    error_message = "Separate test credentials must coexist with the two live secrets."
  }
}

run "public_checkout_with_every_value" {
  command = plan
  variables {
    console_bundle_dir     = "tests/fixtures/bundle"
    order_db               = true
    order_db_bound         = true
    checkout_open          = true
    checkout_price_ids     = { personal = "price_test1" }
    stripe_secret_key      = "rk_test_fixture"
    stripe_publishable_key = "pk_test_synthetic"
    stripe_webhook_secret  = "whsec_fixture"
    checkout_coupons       = { arcforge-team-server = { coupon = "co_fixture1", products = ["team-server"] } }
    gst_tax_rates          = { exclusive = "txr_fixtureex", inclusive = "txr_fixtureinc" }
    portal_configuration   = "bpc_fixture1"
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "PORTAL_CONFIGURATION"]) == "bpc_fixture1"
    error_message = "The portal binding is tofu/stripe's portal_configuration_id output."
  }

  assert {
    condition     = alltrue([for b in cloudflare_workers_script.console["console"].bindings : !startswith(b.name, "SANDBOX_")])
    error_message = "No sandbox bindings by default."
  }
  assert {
    condition     = alltrue([for b in cloudflare_workers_script.console["console"].bindings : !startswith(b.name, "PAYG_TEST_")])
    error_message = "No prepaid bindings by default."
  }

  assert {
    condition     = jsondecode(one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "GST_TAX_RATES"])) == { exclusive = "txr_fixtureex", inclusive = "txr_fixtureinc" }
    error_message = "The GST binding is tofu/stripe's gst_tax_rates output."
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "STRIPE_TAX"]) == "automatic"
    error_message = "Stripe Tax decides GST from the billing address by default (Samuel, 16 Nov 2026)."
  }

  assert {
    condition     = cloudflare_zero_trust_access_policy.checkout_public[0].decision == "bypass" && contains([for d in cloudflare_zero_trust_access_application.checkout_public[0].destinations : d.uri], "platform.arcforge.au/webhooks/stripe") && !anytrue([for d in cloudflare_zero_trust_access_application.checkout_public[0].destinations : strcontains(d.uri, "/api")])
    error_message = "The buy pages, checkout routes and webhook are public; no /api path is."
  }

  assert {
    condition     = jsondecode(one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "CHECKOUT_CATALOGUE"])) == [{ sku = "personal", label = "Personal claw", price_id = "price_test1", price_state = "draft", price_aud_month = jsondecode(file("../../catalogue/boxes.json")).personal.draft_price_aud_month, router_budget_aud_month = jsondecode(file("../../catalogue/boxes.json")).personal.router_budget_aud_month, summary = jsondecode(file("../../catalogue/plan-copy.json")).personal.summary }]
    error_message = "The catalogue binding lists each priced product with its catalogue label, price state, monthly price and AI spend limit."
  }

  assert {
    condition     = alltrue([for n in ["STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "TURNSTILE_SECRET_KEY"] : one([for b in cloudflare_workers_script.console["console"].bindings : b.type if b.name == n]) == "secret_text"]) && one([for b in cloudflare_workers_script.console["console"].bindings : b.type if b.name == "CHECKOUT_LIMITER"]) == "ratelimit"
    error_message = "The Stripe and Turnstile secrets are secret bindings; the limiter is the native rate limit."
  }

  assert {
    condition     = cloudflare_workers_script.console["console"].assets.config.run_worker_first == ["/*"]
    error_message = "The Worker answers the checkout routes and the buy pages before the static files."
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.type if b.name == "STRIPE_PUBLISHABLE_KEY"]) == "plain_text" && one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "STRIPE_PUBLISHABLE_KEY"]) == "pk_test_synthetic"
    error_message = "The public Stripe.js key is an explicit non-secret binding, never a secret lookup."
  }

  # Go-live drips in (Samuel, 13 Nov 2026): the Worker gets each product's
  # price state and the coupons a staff grant may apply.
  assert {
    condition     = jsondecode(one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "CHECKOUT_COUPONS"])) == { arcforge-team-server = { coupon = "co_fixture1", products = ["team-server"] } }
    error_message = "The coupons binding is tofu/stripe's promotion_coupons output."
  }
}

run "a_restricted_live_key_is_accepted" {
  command = plan
  variables {
    console_bundle_dir    = "tests/fixtures/bundle"
    order_db              = true
    order_db_bound        = true
    checkout_open         = true
    checkout_price_ids    = { personal = "price_live1" }
    stripe_secret_key     = "rk_live_fixture"
    stripe_webhook_secret = "whsec_fixture"
  }

  # Before stripe-values places the tax rates there is no GST binding, and
  # the Worker sells live only a fully waived order.
  assert {
    condition     = length([for b in cloudflare_workers_script.console["console"].bindings : b if b.name == "GST_TAX_RATES"]) == 0
    error_message = "No GST binding until tofu/stripe's tax rates are placed."
  }
}

run "stripe_tax_off_gives_the_fixed_rate_only" {
  command = plan
  variables {
    console_bundle_dir    = "tests/fixtures/bundle"
    order_db              = true
    order_db_bound        = true
    checkout_open         = true
    checkout_price_ids    = { personal = "price_test1" }
    stripe_secret_key     = "rk_test_fixture"
    stripe_webhook_secret = "whsec_fixture"
    gst_tax_rates         = { exclusive = "txr_fixtureex", inclusive = "txr_fixtureinc" }
    stripe_tax            = false
  }

  assert {
    condition     = length([for b in cloudflare_workers_script.console["console"].bindings : b if b.name == "STRIPE_TAX"]) == 0 && length([for b in cloudflare_workers_script.console["console"].bindings : b if b.name == "GST_TAX_RATES"]) == 1
    error_message = "stripe_tax = false gives no STRIPE_TAX binding: the fixed GST rate goes on every line."
  }
}

run "gst_tax_rates_must_be_stripe_ids" {
  command = plan
  variables {
    gst_tax_rates = { exclusive = "10", inclusive = "txr_ok" }
  }
  expect_failures = [var.gst_tax_rates]
}

run "portal_configuration_must_be_a_stripe_id" {
  command = plan
  variables {
    portal_configuration = "cs_evil"
  }
  expect_failures = [var.portal_configuration]
}

run "no_checkout_without_its_values" {
  command = plan
  variables {
    order_db       = true
    order_db_bound = true
    checkout_open  = true
  }
  expect_failures = [var.checkout_open]
}

run "no_live_or_unrestricted_stripe_key" {
  command = plan
  variables {
    stripe_secret_key = "sk_live_fixture"
  }
  expect_failures = [var.stripe_secret_key]
}

run "only_catalogue_products_on_sale" {
  command = plan
  variables {
    order_db              = true
    order_db_bound        = true
    checkout_open         = true
    checkout_price_ids    = { unknown = "price_test1" }
    stripe_secret_key     = "rk_test_fixture"
    stripe_webhook_secret = "whsec_fixture"
  }
  expect_failures = [terraform_data.catalogue_check]
}

run "no_credits_when_off" {
  command = plan
  variables {
    console_bundle_dir = "tests/fixtures/bundle"
  }

  assert {
    condition     = length([for b in cloudflare_workers_script.console["console"].bindings : b if contains(["CREDITS_MODE", "CREDIT_PACKS", "METRONOME_CONFIG", "METRONOME_API_KEY"], b.name)]) == 0
    error_message = "No credits binding until credits is true."
  }
}

run "credits_with_every_value" {
  command = plan
  variables {
    console_bundle_dir    = "tests/fixtures/bundle"
    order_db              = true
    order_db_bound        = true
    checkout_open         = true
    checkout_price_ids    = { personal = "price_test1" }
    stripe_secret_key     = "rk_test_fixture"
    stripe_webhook_secret = "whsec_fixture"
    credits               = true
    credit_packs          = [{ sku = "credits-50", label = "A$50 of credit", price_id = "price_test50", price_cents = 5000, commit_cents = 4545 }]
    metronome_config      = { rate_card_id = "00000000-0000-4000-8000-000000000001", credit_product_id = "00000000-0000-4000-8000-000000000002", credit_type_id = "00000000-0000-4000-8000-000000000003" }
    metronome_api_key     = "fixture-metronome-key"
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "CREDITS_MODE"]) == "sandbox" && jsondecode(one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "CREDIT_PACKS"])) == [{ sku = "credits-50", label = "A$50 of credit", price_id = "price_test50", price_cents = 5000, commit_cents = 4545 }]
    error_message = "The Worker gets sandbox mode and the packs as the JSON credits.ts reads."
  }

  assert {
    condition     = jsondecode(one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "METRONOME_CONFIG"])).credit_type_id == "00000000-0000-4000-8000-000000000003" && one([for b in cloudflare_workers_script.console["console"].bindings : b.type if b.name == "METRONOME_API_KEY"]) == "secret_text"
    error_message = "The Metronome IDs are plain text; the Metronome key is a secret binding."
  }

  assert {
    condition     = keys(jsondecode(one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "METRONOME_CONFIG"]))) == ["credit_product_id", "credit_type_id", "rate_card_id"]
    error_message = "Three IDs give the same binding as before: no null AI or allowance product."
  }
}

run "metronome_values_gives_the_ai_allowance_products" {
  command = plan
  variables {
    console_bundle_dir    = "tests/fixtures/bundle"
    order_db              = true
    order_db_bound        = true
    checkout_open         = true
    checkout_price_ids    = { personal = "price_test1" }
    stripe_secret_key     = "rk_test_fixture"
    stripe_webhook_secret = "whsec_fixture"
    credits               = true
    credit_packs          = [{ sku = "credits-50", label = "A$50 of credit", price_id = "price_test50", price_cents = 5000, commit_cents = 4545 }]
    metronome_config      = { rate_card_id = "00000000-0000-4000-8000-000000000001", credit_product_id = "00000000-0000-4000-8000-000000000002", credit_type_id = "00000000-0000-4000-8000-000000000003", ai_product_id = "00000000-0000-4000-8000-000000000004", allowance_product_id = "00000000-0000-4000-8000-000000000005" }
    metronome_api_key     = "fixture-metronome-key"
  }

  assert {
    condition     = jsondecode(one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "METRONOME_CONFIG"])).allowance_product_id == "00000000-0000-4000-8000-000000000005" && jsondecode(one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "METRONOME_CONFIG"])).ai_product_id == "00000000-0000-4000-8000-000000000004"
    error_message = "The Worker gets the AI use and plan AI allowance products."
  }
}

run "no_ai_product_without_its_allowance_product" {
  command = plan
  variables {
    metronome_config = { rate_card_id = "00000000-0000-4000-8000-000000000001", credit_product_id = "00000000-0000-4000-8000-000000000002", credit_type_id = "00000000-0000-4000-8000-000000000003", ai_product_id = "00000000-0000-4000-8000-000000000004" }
  }
  expect_failures = [var.metronome_config]
}

run "no_credits_without_checkout" {
  command = plan
  variables {
    credits          = true
    credit_packs     = [{ sku = "credits-50", label = "A$50 of credit", price_id = "price_test50", price_cents = 5000, commit_cents = 4545 }]
    metronome_config = { rate_card_id = "00000000-0000-4000-8000-000000000001", credit_product_id = "00000000-0000-4000-8000-000000000002", credit_type_id = "00000000-0000-4000-8000-000000000003" }
  }
  expect_failures = [var.credits]
}

run "no_pack_with_gst_in_the_commit" {
  command = plan
  variables {
    credit_packs = [{ sku = "credits-50", label = "A$50 of credit", price_id = "price_test50", price_cents = 5000, commit_cents = 5000 }]
  }
  expect_failures = [var.credit_packs]
}

run "credits_mode_is_sandbox_or_live" {
  command = plan
  variables {
    credits_mode = "production"
  }
  expect_failures = [var.credits_mode]
}

run "embedded_payment_documents_are_worker_first" {
  command = plan
  variables {
    console_bundle_dir = "tests/fixtures/bundle"
  }
  assert {
    condition     = cloudflare_workers_script.console["console"].assets.config.run_worker_first == ["/*"]
    error_message = "Every initial document and SPA shell must carry the Worker's exact-origin Stripe CSP."
  }
}

run "embedded_public_key_is_plain_text_and_activation_stays_closed" {
  command = plan
  variables {
    console_bundle_dir     = "tests/fixtures/bundle"
    stripe_publishable_key = "pk_test_synthetic"
  }
  assert {
    condition     = !contains([for b in cloudflare_workers_script.console["console"].bindings : b.name], "STRIPE_PUBLISHABLE_KEY") && !var.checkout_open && !var.credits
    error_message = "A public key alone must not activate checkout or credits."
  }
}

run "invalid_embedded_public_key_refused" {
  command = plan
  variables {
    stripe_publishable_key = "sk_test_not_a_public_key"
  }
  expect_failures = [var.stripe_publishable_key]
}

run "no_error_reports_without_the_address" {
  command = plan

  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    sentry_dsn         = ""
  }

  assert {
    condition     = !contains([for b in cloudflare_workers_script.console["console"].bindings : b.name], "SENTRY_DSN")
    error_message = "Without sentry_dsn the Worker gets no Sentry address."
  }
}

run "error_reports_with_the_sentry_address" {
  command = plan

  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    sentry_dsn         = "https://0123abcd@o1.ingest.us.sentry.io/4512"
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "SENTRY_DSN"]) == "https://0123abcd@o1.ingest.us.sentry.io/4512"
    error_message = "sentry_dsn becomes the Worker's plain SENTRY_DSN."
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "CONSOLE_ORIGIN"]) == "https://platform.arcforge.au"
    error_message = "Without the account routes, the error route still gets CONSOLE_ORIGIN, or every page report is refused."
  }
}

run "error_reports_with_the_account_routes_bind_one_origin" {
  command = plan

  variables {
    order_db                      = true
    order_db_bound                = true
    console_bundle_dir            = "tests/fixtures/bundle"
    keycloak_admin_origin         = "https://accounts-admin.arcforge.au"
    keycloak_client_secret        = "test-client-secret"
    keycloak_access_client_id     = "test-id.access"
    keycloak_access_client_secret = "test-access-secret"
    sentry_dsn                    = "https://0123abcd@o1.ingest.us.sentry.io/4512"
  }

  assert {
    condition     = length([for b in cloudflare_workers_script.console["console"].bindings : b if b.name == "CONSOLE_ORIGIN"]) == 1
    error_message = "The account routes and the error route share one CONSOLE_ORIGIN binding."
  }
}

run "sentry_address_must_be_sentry" {
  command = plan

  variables {
    sentry_dsn = "https://key@evil.example/1"
  }

  expect_failures = [var.sentry_dsn]
}

run "no_export_bucket_when_off" {
  command = plan
  variables { console_bundle_dir = "tests/fixtures/bundle" }

  assert {
    condition     = !contains([for b in cloudflare_workers_script.console["console"].bindings : b.name], "BOX_EXPORTS")
    error_message = "No BOX_EXPORTS binding until box_exports is true."
  }
}

run "export_bucket_bound_when_on" {
  command = plan
  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    box_exports        = true
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.bucket_name if b.name == "BOX_EXPORTS"]) == "arcforge-box-exports"
    error_message = "box_exports binds the bootstrap export bucket as the R2 binding BOX_EXPORTS."
  }
}

run "staff_step_up_keeps_both_live_paths_until_console_signin" {
  command = plan

  assert {
    condition     = cloudflare_zero_trust_access_application.step_up[0].domain == "platform.arcforge.au/api/staff/high" && cloudflare_zero_trust_access_application.step_up[0].allowed_idps == toset(["idp-step-up"]) && cloudflare_zero_trust_access_application.step_up[0].session_duration == "15m"
    error_message = "Staff big actions sit behind their own Access app: Arc Forge step-up, 15 minutes."
  }

  assert {
    condition     = [for d in cloudflare_zero_trust_access_application.step_up[0].destinations : d.uri] == ["platform.arcforge.au/api/high", "platform.arcforge.au/api/staff/high"]
    error_message = "While console_signin is off, preserve both existing staff Access destinations."
  }

  assert {
    condition     = length(cloudflare_zero_trust_access_policy.step_up[0].include) == 1 && alltrue([for r in cloudflare_zero_trust_access_policy.step_up[0].include : r.login_method.id == "idp-step-up"])
    error_message = "The step-up path lets in only a fresh Arc Forge step-up sign-in."
  }
}

run "console_signin_off_keeps_access_on_the_whole_console" {
  command = plan
  variables { console_bundle_dir = "tests/fixtures/bundle" }

  assert {
    condition     = cloudflare_zero_trust_access_application.console.domain == "platform.arcforge.au" && length([for b in cloudflare_workers_script.console["console"].bindings : b if contains(["CONSOLE_SIGNIN", "AUTH_LIMITER"], b.name)]) == 0
    error_message = "Until console_signin, Access covers the whole console and the Worker gets no sign-in switch."
  }

  assert {
    condition = toset([for d in cloudflare_zero_trust_access_application.console.destinations : d.uri]) == toset([
      "platform.arcforge.au",
      "platform.arcforge.au/api/high/claws/${var.staff_account_id}/archive",
      "platform.arcforge.au/api/high/claws/${var.staff_account_id}/archive-ready",
      "platform.arcforge.au/api/high/claws/${var.staff_account_id}/cancel-archive",
      "platform.arcforge.au/api/high/claws/${var.staff_account_id}/unarchive",
    ])
    error_message = "Robo Forge can use its four Archive paths with normal Console Access even after new requests close."
  }
}

# platform#1927: the Worker signs customers in at Keycloak; Access keeps
# only the staff paths, so a person with no box takes no Zero Trust seat.
run "console_signin_on_leaves_access_on_staff_paths_only" {
  command = plan

  variables {
    console_signin                = true
    order_db                      = true
    order_db_bound                = true
    console_bundle_dir            = "tests/fixtures/bundle"
    keycloak_admin_origin         = "https://accounts-admin.arcforge.au"
    keycloak_client_secret        = "test-client-secret"
    keycloak_access_client_id     = "test-id.access"
    keycloak_access_client_secret = "test-access-secret"
  }

  assert {
    condition     = cloudflare_zero_trust_access_application.console.domain == "platform.arcforge.au/api/staff" && [for d in cloudflare_zero_trust_access_application.console.destinations : d.uri] == ["platform.arcforge.au/api/staff"]
    error_message = "With console_signin, the console Access app covers only /api/staff."
  }

  assert {
    condition     = [for d in cloudflare_zero_trust_access_application.step_up[0].destinations : d.uri] == ["platform.arcforge.au/api/staff/high"]
    error_message = "With console_signin, /api/high leaves the step-up app: the Worker asks Keycloak for the fresh sign-in."
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "CONSOLE_SIGNIN"]) == "on" && one([for b in cloudflare_workers_script.console["console"].bindings : b.type if b.name == "AUTH_LIMITER"]) == "ratelimit"
    error_message = "With console_signin, the Worker gets the switch and the sign-in rate limit."
  }

  assert {
    condition     = length(cloudflare_zero_trust_access_policy.signed_in.include) == 1 && alltrue([for r in cloudflare_zero_trust_access_policy.signed_in.include : r.oidc.claim_name == "organization" && r.oidc.claim_value == var.staff_account_id && r.oidc.identity_provider_id == "idp-arcforge"])
    error_message = "With console_signin, the staff Access app lets in only members of the Arc Forge account, so no customer takes a seat there."
  }
}

run "archive_step_up_keeps_access_on_the_whole_console" {
  command = plan

  variables {
    box_archive_ids               = ["c2t2pv"]
    order_db                      = true
    order_db_bound                = true
    console_bundle_dir            = "tests/fixtures/bundle"
    keycloak_admin_origin         = "https://accounts-admin.arcforge.au"
    keycloak_client_secret        = "test-client-secret"
    keycloak_access_client_id     = "test-id.access"
    keycloak_access_client_secret = "test-access-secret"
  }

  assert {
    condition     = cloudflare_zero_trust_access_application.console.domain == "platform.arcforge.au" && length([for b in cloudflare_workers_script.console["console"].bindings : b if b.name == "CONSOLE_SIGNIN"]) == 0
    error_message = "Archive step-up keeps the existing console Access app and leaves the normal sign-in switch off."
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "BOX_ARCHIVE_IDS"]) == "c2t2pv" && one([for b in cloudflare_workers_script.console["console"].bindings : b.type if b.name == "AUTH_LIMITER"]) == "ratelimit"
    error_message = "Archive gets the named pilot box and the sign-in rate limit."
  }
}

run "console_signin_needs_the_account_routes" {
  command = plan
  variables { console_signin = true }

  expect_failures = [cloudflare_zero_trust_access_application.console]
}

run "box_removals_off_until_the_runner_takes_them" {
  command = plan
  variables { console_bundle_dir = "tests/fixtures/bundle" }

  assert {
    condition     = length([for b in cloudflare_workers_script.console["console"].bindings : b if b.name == "BOX_REMOVALS"]) == 0
    error_message = "The box delete stays closed until box_removals is set."
  }
}

run "box_removals_on" {
  command = plan

  variables {
    console_bundle_dir            = "tests/fixtures/bundle"
    order_db                      = true
    order_db_bound                = true
    box_removals                  = true
    console_signin                = true
    staff_step_up                 = false
    keycloak_admin_origin         = "https://accounts-admin.arcforge.au"
    keycloak_client_secret        = "test-client-secret"
    keycloak_access_client_id     = "test-id.access"
    keycloak_access_client_secret = "test-access-secret"
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "BOX_REMOVALS"]) == "on"
    error_message = "box_removals gives the Worker BOX_REMOVALS = on."
  }
}

run "box_removals_need_the_order_database" {
  command = plan

  variables {
    box_removals                  = true
    console_signin                = true
    keycloak_admin_origin         = "https://accounts-admin.arcforge.au"
    keycloak_client_secret        = "test-client-secret"
    keycloak_access_client_id     = "test-id.access"
    keycloak_access_client_secret = "test-access-secret"
  }

  # Customer sign-in also refuses absent account routes when the database
  # is unbound. Both guards must reject this configuration.
  expect_failures = [var.box_removals, cloudflare_zero_trust_access_application.console]
}

run "box_resizes_off_until_a_size_is_locked" {
  command = plan
  variables { console_bundle_dir = "tests/fixtures/bundle" }

  assert {
    condition     = length([for b in cloudflare_workers_script.console["console"].bindings : b if b.name == "BOX_SIZES"]) == 0
    error_message = "No size is on sale until box_resizes names one."
  }
}

run "box_resizes_refuse_a_draft_size" {
  command = plan

  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    order_db           = true
    order_db_bound     = true
    box_resizes        = ["team-plus"]
  }

  expect_failures = [terraform_data.box_resizes_check]
}

run "box_resizes_list_a_locked_size" {
  command = plan

  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    catalogue_file     = "tests/fixtures/catalogue-sizes/boxes.json"
    order_db           = true
    order_db_bound     = true
    box_resizes        = ["team-plus"]
  }

  assert {
    condition     = jsondecode(one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "BOX_SIZES"])) == [{ sku = "team-plus", label = "Team Plus", price_aud_month = 586.36, grows_from = ["team"] }]
    error_message = "box_resizes gives the Worker each size with its label, price and the sizes it grows from."
  }
}

run "box_resizes_need_the_order_database" {
  command = plan

  variables {
    box_resizes = ["team-plus"]
  }

  expect_failures = [var.box_resizes]
}

run "support_desk_hand_plan_without_the_key" {
  command = plan

  variables {
    console_bundle_dir     = "tests/fixtures/bundle"
    chatwoot_website_token = "Hm6bkWekS5UQqSgMVVcUdjxW"
  }

  # A hand plan from plan/console.env: the key is in the apply env only.
  # Only the key's binding is left out, so the plan does not show the desk
  # going away.
  assert {
    condition = toset([for b in cloudflare_workers_script.console["console"].bindings : b.name if startswith(b.name, "CHATWOOT_")]) == toset([
      "CHATWOOT_URL", "CHATWOOT_WEBSITE_TOKEN",
    ])
    error_message = "Without the identity key only its binding is left out."
  }
}

run "support_desk_off_without_the_token" {
  command = plan

  variables {
    console_bundle_dir    = "tests/fixtures/bundle"
    chatwoot_identity_key = "identity-key-from-the-inbox"
  }

  assert {
    condition     = length([for b in cloudflare_workers_script.console["console"].bindings : b if startswith(b.name, "CHATWOOT_")]) == 0
    error_message = "Without the inbox token the Worker gets no support desk value."
  }
}

run "support_desk_bound_with_its_key_secret" {
  command = plan

  variables {
    console_bundle_dir     = "tests/fixtures/bundle"
    chatwoot_website_token = "Hm6bkWekS5UQqSgMVVcUdjxW"
    chatwoot_identity_key  = "identity-key-from-the-inbox"
  }

  assert {
    condition = toset([for b in cloudflare_workers_script.console["console"].bindings : "${b.type} ${b.name}" if startswith(b.name, "CHATWOOT_")]) == toset([
      "plain_text CHATWOOT_URL", "plain_text CHATWOOT_WEBSITE_TOKEN", "secret_text CHATWOOT_IDENTITY_KEY",
    ])
    error_message = "The desk's address and the inbox token are plain; the identity key is a secret binding."
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "CHATWOOT_URL"]) == "https://support.arcforge.au"
    error_message = "The desk is support.arcforge.au."
  }
}

run "chatwoot_bridge_keeps_the_destination_key_when_disabled" {
  command = plan

  variables {
    console_bundle_dir = "tests/fixtures/bundle"
  }

  assert {
    condition     = random_password.chatwoot_bridge_destination.length == 48 && !contains([for b in cloudflare_workers_script.console["console"].bindings : b.name], "CHATWOOT_BRIDGE_DESTINATION_KEY")
    error_message = "The destination key stays in state when the bridge is disabled."
  }
}

run "chatwoot_bridge_binds_the_destination_key_as_a_secret" {
  command = plan

  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    chatwoot_bridge = {
      account_id        = 42
      inbox_ids         = [7, 8]
      platform_inbox_id = 7
    }
  }

  assert {
    condition     = random_password.chatwoot_bridge_destination.length == 48 && one([for b in cloudflare_workers_script.console["console"].bindings : b.type if b.name == "CHATWOOT_BRIDGE_DESTINATION_KEY"]) == "secret_text"
    error_message = "The enabled bridge sends the retained destination key to the Worker as a secret."
  }
}

run "bind_private_support_runtime" {
  command = plan
  variables {
    order_db           = true
    order_db_bound     = true
    console_bundle_dir = "tests/fixtures/bundle"
    console_pg_setup   = false
    chatwoot_bridge = {
      account_id        = 42
      inbox_ids         = [7, 8]
      platform_inbox_id = 7
    }
    support_runtime = {
      connector_access_aud = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      portal               = "help"
      locale               = "en-AU"
      agent_id             = "staff-assistant"
      box                  = "bvmb6e"
    }
    keycloak_admin_origin                 = "https://accounts-admin.arcforge.au"
    keycloak_client_secret                = "synthetic"
    keycloak_access_client_id             = "synthetic"
    keycloak_access_client_secret         = "synthetic"
    chatwoot_bridge_webhook_secret        = "synthetic"
    chatwoot_bridge_api_token             = "synthetic"
    chatwoot_bridge_platform_identity_key = "synthetic"
  }

  assert {
    condition = one([
      for b in cloudflare_workers_script.console["console"].bindings :
      b.type == "service" && b.service == "arcforge-support-broker" && b.entrypoint == null
      if b.name == "SUPPORT_RUNTIME"
    ])
    error_message = "Private drafts use the broker's default service entrypoint."
  }
  assert {
    condition = alltrue([for name, value in {
      CONNECTOR_ACCESS_AUD   = var.support_runtime.connector_access_aud
      SUPPORT_DRAFT_PORTAL   = "help"
      SUPPORT_DRAFT_LOCALE   = "en-AU"
      SUPPORT_DRAFT_AGENT_ID = "staff-assistant"
      SUPPORT_DRAFT_BOX      = "bvmb6e"
    } : one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == name && b.type == "plain_text"]) == value])
    error_message = "The connector and private notes must use the configured audience, agent, box, portal and locale."
  }
}

run "support_runtime_without_apply_credentials_stays_off" {
  command = plan
  variables {
    order_db           = true
    order_db_bound     = true
    console_bundle_dir = "tests/fixtures/bundle"
    console_pg_setup   = false
    chatwoot_bridge = {
      account_id        = 42
      inbox_ids         = [7, 8]
      platform_inbox_id = 7
    }
    support_runtime = {
      connector_access_aud = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      portal               = "help"
      locale               = "en-AU"
      agent_id             = "staff-assistant"
      box                  = "bvmb6e"
    }
  }
  assert {
    condition     = length([for b in cloudflare_workers_script.console["console"].bindings : b if startswith(b.name, "SUPPORT_DRAFT_") || contains(["SUPPORT_RUNTIME", "CONNECTOR_ACCESS_AUD"], b.name)]) == 0
    error_message = "Missing account or bridge credentials must leave the connector and RPC disabled."
  }
}

run "support_runtime_rejects_customer_box" {
  command = plan
  variables {
    order_db           = true
    order_db_bound     = true
    console_bundle_dir = "tests/fixtures/bundle"
    console_pg_setup   = false
    chatwoot_bridge = {
      account_id        = 42
      inbox_ids         = [7, 8]
      platform_inbox_id = 7
    }
    support_runtime = {
      connector_access_aud = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      portal               = "help"
      locale               = "en-AU"
      agent_id             = "staff-assistant"
      box                  = "b23456"
    }
  }
  expect_failures = [cloudflare_workers_script.console]
}

run "support_runtime_requires_step_up" {
  command = plan
  variables {
    order_db           = true
    order_db_bound     = true
    console_bundle_dir = "tests/fixtures/bundle"
    console_pg_setup   = false
    chatwoot_bridge = {
      account_id        = 42
      inbox_ids         = [7, 8]
      platform_inbox_id = 7
    }
    support_runtime = {
      connector_access_aud = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      portal               = "help"
      locale               = "en-AU"
      agent_id             = "staff-assistant"
      box                  = "bvmb6e"
    }
    staff_step_up = false
  }
  expect_failures = [var.support_runtime]
}

run "support_desk_url_is_an_origin" {
  command = plan

  variables {
    support_desk_url = "https://support.arcforge.au/app"
  }

  expect_failures = [var.support_desk_url]
}

# PlanetScale Postgres (postgres.tf, docs/plans/planetscale-postgres.md).
run "no_postgres_when_off" {
  command = plan
  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    console_pg_setup   = false
  }

  assert {
    condition     = length(cloudflare_hyperdrive_config.console_pg) == 0 && length(cloudflare_hyperdrive_config.console_pg_admin) == 0 && length(random_password.console_pg) == 0
    error_message = "No Hyperdrive config and no login password until a Postgres flag is on."
  }

  assert {
    condition     = length(setintersection(toset([for b in cloudflare_workers_script.console["console"].bindings : b.name]), toset(["CONSOLE_PG", "CONSOLE_PG_SYSTEM", "CONSOLE_PG_ADMIN", "PG_APP_A_PASSWORD", "PG_APP_B_PASSWORD", "PG_SYSTEM_A_PASSWORD", "PG_SYSTEM_B_PASSWORD", "CONSOLE_WRITE_FREEZE"]))) == 0
    error_message = "The Worker gets no Postgres binding while both flags are off: it stays on D1."
  }
}

run "postgres_setup_needs_the_organization" {
  command = plan
  variables {
    console_pg_setup         = true
    planetscale_organization = ""
  }
  expect_failures = [var.console_pg_setup]
}

run "postgres_needs_the_host" {
  command = plan
  variables { console_pg = true }
  expect_failures = [var.console_pg]
}

run "postgres_host_is_only_a_host" {
  command = plan
  variables { console_pg_host = "postgres://user:pw@db.example.com:5432" }
  expect_failures = [var.console_pg_host]
}

run "postgres_setup_binds_admin_and_passwords" {
  command = plan
  variables {
    console_bundle_dir       = "tests/fixtures/bundle"
    console_pg_setup         = true
    planetscale_organization = "arcforge"
  }

  assert {
    condition     = cloudflare_hyperdrive_config.console_pg_admin[0].name == "arcforge-console-admin" && jsondecode(cloudflare_hyperdrive_config.console_pg_admin[0].integration).database_name == "arcforge-console" && cloudflare_hyperdrive_config.console_pg_admin[0].caching.disabled
    error_message = "Setup makes the admin Hyperdrive config on the arcforge-console database, with no read cache."
  }

  assert {
    condition     = toset([for b in cloudflare_workers_script.console["console"].bindings : b.name if contains(["CONSOLE_PG", "CONSOLE_PG_SYSTEM", "CONSOLE_PG_ADMIN", "PG_APP_A_PASSWORD", "PG_APP_B_PASSWORD", "PG_SYSTEM_A_PASSWORD", "PG_SYSTEM_B_PASSWORD"], b.name)]) == toset(["CONSOLE_PG_ADMIN", "PG_APP_A_PASSWORD", "PG_APP_B_PASSWORD", "PG_SYSTEM_A_PASSWORD", "PG_SYSTEM_B_PASSWORD"])
    error_message = "Setup binds the admin config and the four login passwords (two slots), and not the login configs: the Worker stays on D1."
  }

  assert {
    condition     = alltrue([for b in cloudflare_workers_script.console["console"].bindings : b.type == "secret_text" if startswith(b.name, "PG_")])
    error_message = "The login passwords are Worker secrets."
  }
}

run "postgres_on_binds_the_two_logins" {
  command = plan
  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    console_pg         = true
    console_pg_setup   = false
    console_pg_host    = "aws-ap-southeast-2.pg.psdb.cloud"
  }

  assert {
    condition     = cloudflare_hyperdrive_config.console_pg["app"].origin.user == "console_app_login_a" && cloudflare_hyperdrive_config.console_pg["system"].origin.user == "console_system_login_a" && alltrue([for c in cloudflare_hyperdrive_config.console_pg : c.caching.disabled && c.origin.host == "aws-ap-southeast-2.pg.psdb.cloud" && c.origin_connection_limit <= 20])
    error_message = "One Hyperdrive config per scope, slot a, on the given host, with no read cache and a connection limit."
  }

  assert {
    condition     = toset([for b in cloudflare_workers_script.console["console"].bindings : b.name if b.type == "hyperdrive"]) == toset(["CONSOLE_PG", "CONSOLE_PG_SYSTEM"]) && !anytrue([for b in cloudflare_workers_script.console["console"].bindings : startswith(b.name, "PG_")])
    error_message = "console_pg binds CONSOLE_PG and CONSOLE_PG_SYSTEM; the passwords and admin config go with setup."
  }
}

run "postgres_slot_b_rotates_the_logins" {
  command = plan
  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    console_pg         = true
    console_pg_host    = "aws-ap-southeast-2.pg.psdb.cloud"
    console_pg_slot    = "b"
  }

  assert {
    condition     = cloudflare_hyperdrive_config.console_pg["app"].origin.user == "console_app_login_b" && cloudflare_hyperdrive_config.console_pg["system"].origin.user == "console_system_login_b" && length(random_password.console_pg) == 4
    error_message = "Slot b points both configs at the b logins; both slots keep a password."
  }
}

run "postgres_slot_is_a_or_b" {
  command = plan
  variables { console_pg_slot = "c" }
  expect_failures = [var.console_pg_slot]
}

run "no_backups_or_schedule_when_off" {
  command = plan
  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    console_pg         = true
    console_pg_host    = "aws-ap-southeast-2.pg.psdb.cloud"
  }

  assert {
    condition     = length(cloudflare_workers_cron_trigger.console) == 0 && length(random_bytes.console_pg_backup) == 0 && output.console_pg_backup_key == null
    error_message = "Without console_pg_backups there is no copy key, no key output and no schedule."
  }
}

run "backups_need_postgres" {
  command = plan
  variables { console_pg_backups = true }
  expect_failures = [var.console_pg_backups]
}

run "backups_bind_the_bucket_key_and_night_schedule" {
  command = plan
  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    console_pg         = true
    console_pg_host    = "aws-ap-southeast-2.pg.psdb.cloud"
    console_pg_backups = true
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.bucket_name if b.name == "PG_BACKUPS" && b.type == "r2_bucket"]) == "arcforge-console-pg-backups" && one([for b in cloudflare_workers_script.console["console"].bindings : b.type if b.name == "PG_BACKUP_KEY"]) == "secret_text" && random_bytes.console_pg_backup[0].length == 32
    error_message = "console_pg_backups binds the backup bucket and a 32-byte key as a secret."
  }

  assert {
    condition     = length(cloudflare_workers_cron_trigger.console["console"].schedules) == 1 && cloudflare_workers_cron_trigger.console["console"].schedules[0].cron == "30 16 * * *"
    error_message = "The Worker's one schedule is the nightly copy at 16:30 UTC (pg/backup.ts BACKUP_CRON)."
  }
}

run "write_freeze_binds_one_plain_flag" {
  command = plan
  variables {
    console_bundle_dir   = "tests/fixtures/bundle"
    console_write_freeze = true
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "CONSOLE_WRITE_FREEZE"]) == "true" && length(cloudflare_hyperdrive_config.console_pg) == 0
    error_message = "console_write_freeze gives the Worker CONSOLE_WRITE_FREEZE = true and nothing else."
  }
}

run "box_removals_need_customer_signin" {
  command = plan
  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    box_removals       = true
    order_db           = true
    order_db_bound     = true
    console_signin     = false
  }
  expect_failures = [var.box_removals]
}

run "target_two_prepaid" {
  command = plan
  variables {
    order_runner_api    = true
    console_bundle_dir  = "tests/fixtures/bundle"
    order_db            = true
    order_db_bound      = true
    checkout_open       = true
    checkout_price_ids  = { personal = "price_live" }
    payg_test_stripe    = "rk_test_${format("%024d", 1)}"
    payg_test_signature = "whsec_${format("%024d", 2)}"
    payg_test_meter     = format("%032d", 3)
    payg_test = {
      account       = "cmanat"
      uid           = "33333333-3333-4333-8333-333333333333"
      order         = "11111111-1111-4111-8111-111111111111"
      candidate     = format("%040d", 4)
      database      = "66666666-6666-4666-8666-666666666666"
      usageProduct  = "77777777-7777-4777-8777-777777777777"
      price         = "price_trial"
      stripeAccount = "acct_trial"
      start         = 1800000000000
      expires       = 1800003600000
      hourlyE8      = 10000000
      holdE8        = 20000000
    }
  }
  assert {
    condition     = length([for b in cloudflare_workers_script.console["console"].bindings : b.name if startswith(b.name, "PAYG_TEST_")]) == 5 && jsondecode(one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "PAYG_TEST_SETTINGS"])).holdE8 == 20000000
    error_message = "The Worker needs exactly five dedicated trial bindings and integer credit values."
  }
}

run "target_two_without_runner" {
  command = plan
  variables {
    console_bundle_dir  = "tests/fixtures/bundle"
    order_db            = true
    order_db_bound      = true
    checkout_open       = true
    checkout_price_ids  = { personal = "price_live" }
    payg_test_stripe    = "rk_test_${format("%024d", 1)}"
    payg_test_signature = "whsec_${format("%024d", 2)}"
    payg_test_meter     = format("%032d", 3)
    payg_test = {
      account       = "cmanat"
      uid           = "33333333-3333-4333-8333-333333333333"
      order         = "11111111-1111-4111-8111-111111111111"
      candidate     = format("%040d", 4)
      database      = "66666666-6666-4666-8666-666666666666"
      usageProduct  = "77777777-7777-4777-8777-777777777777"
      price         = "price_trial"
      stripeAccount = "acct_trial"
      start         = 1800000000000
      expires       = 1800003600000
      hourlyE8      = 10000000
      holdE8        = 20000000
    }
  }
  expect_failures = [cloudflare_workers_script.console["console"]]
}

run "target_two_reused_signing_secret" {
  command = plan
  variables {
    order_runner_api      = true
    stripe_webhook_secret = "whsec_${format("%024d", 2)}"
    console_bundle_dir    = "tests/fixtures/bundle"
    order_db              = true
    order_db_bound        = true
    checkout_open         = true
    checkout_price_ids    = { personal = "price_live" }
    payg_test_stripe      = "rk_test_${format("%024d", 1)}"
    payg_test_signature   = "whsec_${format("%024d", 2)}"
    payg_test_meter       = format("%032d", 3)
    payg_test = {
      account       = "cmanat"
      uid           = "33333333-3333-4333-8333-333333333333"
      order         = "11111111-1111-4111-8111-111111111111"
      candidate     = format("%040d", 4)
      database      = "66666666-6666-4666-8666-666666666666"
      usageProduct  = "77777777-7777-4777-8777-777777777777"
      price         = "price_trial"
      stripeAccount = "acct_trial"
      start         = 1800000000000
      expires       = 1800003600000
      hourlyE8      = 10000000
      holdE8        = 20000000
    }
  }
  expect_failures = [cloudflare_workers_script.console["console"]]
}

run "target_two_pair" {
  command = plan
  variables {
    serve_hostname = true
    target2_pair = {
      phase     = "connect"
      order     = "11111111-1111-4111-8111-111111111111"
      hold      = "22222222-2222-4222-8222-222222222222"
      candidate = format("%040d", 4)
    }
    order_runner_api    = true
    console_bundle_dir  = "tests/fixtures/bundle"
    order_db            = true
    order_db_bound      = true
    checkout_open       = true
    checkout_price_ids  = { personal = "price_live" }
    payg_test_stripe    = "rk_test_${format("%024d", 1)}"
    payg_test_signature = "whsec_${format("%024d", 2)}"
    payg_test_meter     = format("%032d", 3)
    payg_test = {
      account       = "cmanat"
      uid           = "33333333-3333-4333-8333-333333333333"
      order         = "11111111-1111-4111-8111-111111111111"
      candidate     = format("%040d", 4)
      database      = "66666666-6666-4666-8666-666666666666"
      usageProduct  = "77777777-7777-4777-8777-777777777777"
      price         = "price_trial"
      stripeAccount = "acct_trial"
      start         = 1800000000000
      expires       = 1800003600000
      hourlyE8      = 10000000
      holdE8        = 20000000
    }
  }
  assert {
    condition     = length(cloudflare_zero_trust_access_service_token.target2_box) == 1 && length([for b in cloudflare_workers_script.console["console"].bindings : b.name if startswith(b.name, "TARGET2_")]) == 4
    error_message = "The trial requires its own box token and only the four pair bindings."
  }
}
run "target_two_mismatch" {
  command = plan
  variables {
    serve_hostname = true
    target2_pair = {
      phase     = "connect"
      order     = "44444444-4444-4444-8444-444444444444"
      hold      = "22222222-2222-4222-8222-222222222222"
      candidate = format("%040d", 4)
    }
    order_runner_api    = true
    console_bundle_dir  = "tests/fixtures/bundle"
    order_db            = true
    order_db_bound      = true
    checkout_open       = true
    checkout_price_ids  = { personal = "price_live" }
    payg_test_stripe    = "rk_test_${format("%024d", 1)}"
    payg_test_signature = "whsec_${format("%024d", 2)}"
    payg_test_meter     = format("%032d", 3)
    payg_test = {
      account       = "cmanat"
      uid           = "33333333-3333-4333-8333-333333333333"
      order         = "11111111-1111-4111-8111-111111111111"
      candidate     = format("%040d", 4)
      database      = "66666666-6666-4666-8666-666666666666"
      usageProduct  = "77777777-7777-4777-8777-777777777777"
      price         = "price_trial"
      stripeAccount = "acct_trial"
      start         = 1800000000000
      expires       = 1800003600000
      hourlyE8      = 10000000
      holdE8        = 20000000
    }
  }
  expect_failures = [cloudflare_workers_script.console]
}

run "target_two_disconnect" {
  command = plan
  variables {
    serve_hostname     = true
    console_bundle_dir = "tests/fixtures/bundle"
    target2_pair = {
      phase     = "disconnect"
      order     = "11111111-1111-4111-8111-111111111111"
      hold      = "22222222-2222-4222-8222-222222222222"
      candidate = format("%040d", 4)
    }
  }
  assert {
    condition     = length(cloudflare_zero_trust_access_service_token.target2_box) == 0 && length([for b in cloudflare_workers_script.console["console"].bindings : b.name if startswith(b.name, "TARGET2_")]) == 0 && cloudflare_workers_script.console["console"].migrations.new_tag == "target2-v1"
    error_message = "No Target 2 token or binding may remain."
  }
}

run "target_two_retire" {
  command = plan
  variables {
    serve_hostname     = true
    console_bundle_dir = "tests/fixtures/bundle"
    target2_pair = {
      phase     = "retire"
      order     = "11111111-1111-4111-8111-111111111111"
      hold      = "22222222-2222-4222-8222-222222222222"
      candidate = format("%040d", 4)
    }
  }
  assert {
    condition     = length(cloudflare_zero_trust_access_service_token.target2_box) == 0 && length([for b in cloudflare_workers_script.console["console"].bindings : b.name if startswith(b.name, "TARGET2_")]) == 0 && cloudflare_workers_script.console["console"].migrations.new_tag == "target2-retired"
    error_message = "No Target 2 token or binding may remain."
  }
}

run "target_two_without_bundle" {
  command = plan
  variables {
    target2_pair = {
      phase     = "connect"
      order     = "11111111-1111-4111-8111-111111111111"
      hold      = "22222222-2222-4222-8222-222222222222"
      candidate = format("%040d", 4)
    }
  }
  expect_failures = [terraform_data.target2_identity]
}

run "target_two_pin_identity" {
  command = apply
  plan_options {
    target = [terraform_data.target2_identity]
  }
  variables {
    serve_hostname     = true
    console_bundle_dir = "tests/fixtures/bundle"
    target2_pair = {
      phase     = "connect"
      order     = "11111111-1111-4111-8111-111111111111"
      hold      = "22222222-2222-4222-8222-222222222222"
      candidate = format("%040d", 4)
    }
  }

}

run "target_two_refuse_relabel" {
  command = plan
  plan_options {
    target = [terraform_data.target2_identity]
  }
  variables {
    serve_hostname     = true
    console_bundle_dir = "tests/fixtures/bundle"
    target2_pair = {
      phase     = "disconnect"
      order     = "11111111-1111-4111-8111-111111111111"
      hold      = "22222222-2222-4222-8222-222222222222"
      candidate = format("%040d", 5)
    }
  }
  expect_failures = [terraform_data.target2_identity]
}

run "dev_store_before_activation" {
  command = plan
  variables {
    order_db               = true
    order_db_bound         = true
    dev_credit_store_order = "33333333-3333-4333-8333-333333333333"
    console_bundle_dir     = "tests/fixtures/bundle"
  }
  assert {
    condition     = cloudflare_d1_database.dev_credit[0].name == "dev-credit-33333333-3333-4333-8333-333333333333" && length(local.dev_credit_bindings) == 0
    error_message = "Creating an order store must not turn on credit orders."
  }
}
run "dev_credit_refuses_unmanaged_store" {
  command = plan
  variables {
    console_signin                = true
    order_db                      = true
    order_db_bound                = true
    order_runner_api              = true
    console_bundle_dir            = "tests/fixtures/bundle"
    keycloak_admin_origin         = "https://accounts-admin.arcforge.au"
    keycloak_client_secret        = "test-client-secret"
    keycloak_access_client_id     = "test-id.access"
    keycloak_access_client_secret = "test-access-secret"
    dev_credit = {
      database   = "66666666-6666-4666-8666-666666666666"
      account_id = "chqdyg"
      buyer_uid  = "11111111-1111-4111-8111-111111111111"
      order_id   = "33333333-3333-4333-8333-333333333333"
      box_id     = "b7k2mq"
    }
  }
  expect_failures = [cloudflare_workers_script.console]
}

run "dev_credit_binds_matching_store" {
  command = plan
  override_resource {
    target = cloudflare_d1_database.dev_credit
    values = { id = "66666666-6666-4666-8666-666666666666" }
  }
  variables {
    dev_credit_store_order        = "33333333-3333-4333-8333-333333333333"
    console_signin                = true
    order_db                      = true
    order_db_bound                = true
    order_runner_api              = true
    console_bundle_dir            = "tests/fixtures/bundle"
    keycloak_admin_origin         = "https://accounts-admin.arcforge.au"
    keycloak_client_secret        = "test-client-secret"
    keycloak_access_client_id     = "test-id.access"
    keycloak_access_client_secret = "test-access-secret"
    dev_credit = {
      database   = "66666666-6666-4666-8666-666666666666"
      account_id = "chqdyg"
      buyer_uid  = "11111111-1111-4111-8111-111111111111"
      order_id   = "33333333-3333-4333-8333-333333333333"
      box_id     = "b7k2mq"
    }
  }
  assert {
    condition     = length(local.dev_credit_bindings) == 2 && local.dev_credit_bindings[0].id == output.dev_credit_store_id
    error_message = "Only bind the order's managed database."
  }
}

run "private_agent_services" {
  command = plan
  variables {
    console_bundle_dir = "tests/fixtures/bundle"
    agent_services = {
      inventory = "test-inventory"
      grants    = "test-grants"
      activity  = "test-activity"
    }
  }
  assert {
    condition = { for b in cloudflare_workers_script.console["console"].bindings : b.name => b.service if b.type == "service" } == {
      ARC_FORGE_INVENTORY = "test-inventory"
      ARC_FORGE_GRANTS    = "test-grants"
      ARC_FORGE_ACTIVITY  = "test-activity"
    }
    error_message = "The three private services must use the names expected by the console Worker."
  }
}
