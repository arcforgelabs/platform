# Plans the switches as this commit holds them: what a gateway apply of it
# makes.
# tests/plan.tftest.hcl tests each switch on and off. Run from tofu/console:
#   tofu init -backend=false && tofu test

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
  }
  mock_data "cloudflare_zero_trust_access_identity_providers" {
    defaults = {
      result = [
        { id = "idp-arcforge", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-step-up", type = "oidc", name = "Arc Forge step-up", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
      ]
    }
  }
}

variables {
  state_passphrase = "test-passphrase-that-is-long-enough-000"
  customers_dir    = "tests/fixtures/customers"
  # Placed in plan/ and apply/console.env by platform-console stripe-values
  # (Deploy #1294 part A: 2 box prices, 1 coupon). Synthetic IDs here.
  checkout_price_ids = { "personal" = "price_synthetic0personal", "team-server" = "price_synthetic0teamserver" }
  checkout_coupons   = { "arcforge-team-server" = { coupon = "coupon_synthetic", products = ["team-server"] } }
}

# The console with its checkout open:
# the Worker from the bundle of this commit at its address, the order
# database bound (migrations 0001 to 0008 run before the apply), the runner
# API and the checkout with the live publishable key. No account value and no
# Stripe secret is in the test, as in a plan with the plan key: those come
# from the apply env.
run "the_switches_as_they_stand" {
  command = plan

  assert {
    condition     = cloudflare_workers_script.console["console"].content_sha256 == filesha256("bundle/dist-worker/index.js") && cloudflare_workers_custom_domain.console["console"].hostname == "platform.arcforge.au"
    error_message = "Main deploys the Worker from bundle/ at platform.arcforge.au."
  }

  assert {
    condition     = length(cloudflare_d1_database.orders) == 1 && length(cloudflare_zero_trust_access_application.order_runner) == 1
    error_message = "Main makes the order database and the runner API."
  }

  assert {
    condition     = length(cloudflare_zero_trust_access_service_token.staff_preview) == 1 && cloudflare_zero_trust_access_application.staff_preview[0].domain == "platform.arcforge.au/api/runner/staff-preview" && length(cloudflare_zero_trust_access_policy.staff_preview[0].include) == 1
    error_message = "The preview needs its own service, single policy and lookup subtree."
  }

  assert {
    condition     = toset([for b in cloudflare_workers_script.console["console"].bindings : b.name]) == toset(["ASSETS", "CLAWS", "ACCESS_TEAM_DOMAIN", "ACCESS_AUD", "ACCOUNTS_URL", "RUNNER_ACCESS_AUD", "RUNNER_CLIENT_ID", "STAFF_PREVIEW_ACCESS_AUD", "STAFF_PREVIEW_CLIENT_ID", "CHECKOUT_DB", "CHECKOUT_LIMITER", "CHECKOUT_ORIGIN", "CHECKOUT_CATALOGUE", "STRIPE_PUBLISHABLE_KEY", "CHECKOUT_COUPONS", "STRIPE_TAX", "TURNSTILE_SITE_KEY", "TURNSTILE_SECRET_KEY", "SENTRY_DSN", "CONSOLE_ORIGIN", "STEP_UP_AUD", "CONSOLE_PG_ADMIN", "PG_APP_A_PASSWORD", "PG_APP_B_PASSWORD", "PG_SYSTEM_A_PASSWORD", "PG_SYSTEM_B_PASSWORD"])
    error_message = "With no apply-env values, the Worker gets the runner API, the order database, the checkout bindings and Stripe Tax, the staff step-up audience, the Postgres setup config and four login passwords (console_pg_setup on), and no credits or fixed GST binding."
  }

  assert {
    condition     = startswith(var.stripe_publishable_key, "pk_live_") && one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "STRIPE_PUBLISHABLE_KEY"]) == var.stripe_publishable_key
    error_message = "Main binds a live publishable key for the checkout."
  }

  assert {
    condition     = length(cloudflare_zero_trust_access_application.checkout_public) == 1 && length(cloudflare_turnstile_widget.checkout) == 1 && length(terraform_data.catalogue_check) == 1
    error_message = "Main opens the checkout: its public paths, Turnstile and the catalogue check."
  }
}

run "only_robo_forge_can_start_a_new_archive_with_the_account_bindings" {
  command = plan

  variables {
    box_archive_ids               = ["c235hc"]
    keycloak_admin_origin         = "https://accounts-admin.arcforge.au"
    keycloak_client_secret        = "test-client-secret"
    keycloak_access_client_id     = "test-id.access"
    keycloak_access_client_secret = "test-access-secret"
  }

  assert {
    condition     = one([for b in cloudflare_workers_script.console["console"].bindings : b.text if b.name == "BOX_ARCHIVE_IDS"]) == "c235hc"
    error_message = "The production archive pilot admits only Robo Forge."
  }
}

run "archive_pilot_refuses_a_deploy_without_account_bindings" {
  command = plan
  variables { box_archive_ids = ["c235hc"] }

  expect_failures = [cloudflare_zero_trust_access_application.console]
}
