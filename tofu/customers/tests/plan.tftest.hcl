# Plans the stack against fake providers: no credential, no network. Run
# from tofu/customers:
#   tofu init -backend=false && tofu test
# It proves what a customer file turns into, not that the providers accept it.

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
  }
  mock_data "cloudflare_zero_trust_access_identity_providers" {
    defaults = {
      result = [
        { id = "idp-google", type = "google", name = "Google", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-otp", type = "onetimepin", name = "One-time PIN", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
        { id = "idp-arcforge", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
      ]
    }
  }
  mock_resource "cloudflare_zero_trust_tunnel_cloudflared" {
    defaults = { id = "11111111-2222-3333-4444-555555555555" }
  }
  mock_resource "cloudflare_zero_trust_access_application" {
    defaults = { aud = "aud-tag-for-test" }
  }
  mock_resource "cloudflare_zero_trust_access_service_token" {
    defaults = { id = "svc-token-build" }
  }
  mock_data "cloudflare_zero_trust_tunnel_cloudflared_token" {
    defaults = { token = "eyJhIjoic3ludGhldGljLXR1bm5lbC10b2tlbiJ9" }
  }
}

mock_provider "linode" {
  mock_resource "linode_firewall" {
    defaults = { id = "212351051" }
  }
}
mock_provider "tailscale" {}

variables {
  support_ssh_roster_file = "tests/fixtures/support-ssh-disabled.json"
  state_passphrase        = "test-passphrase-that-is-long-enough-000"
  linode_token            = "test"
  tailscale_oauth_client  = "tskey-client-kTEST-notreal"
  gateway_ssh_public_key  = "ssh-ed25519 AAAATEST gateway"
  customers_dir           = "tests/fixtures/one"
  # These runs plan the shared state (the default workspace), so every
  # fixture box is named as a box of the shared state. tests/state plans the own
  # state of one box.
  shared_state_boxes = ["cacme0", "czed00", "cqrs00", "c7k2mq", "b4x9tz"]
}

run "two_customers" {
  command = plan

  assert {
    condition     = toset(keys(module.gateway)) == toset(["cacme0", "czed00"])
    error_message = "One Gateway per customer file."
  }

  # Access
  assert {
    condition     = module.gateway["cacme0"].hostname == "cacme0.arcforge.space" && module.gateway["cacme0"].widget_hostname == "cacme0-widgets.arcforge.space"
    error_message = "Host names."
  }
  assert {
    condition     = cloudflare_zero_trust_access_group.support[0].name == "Arc Forge support (customers)" && length(cloudflare_zero_trust_access_group.support[0].include) == 1
    error_message = "One shared support group, with the support address once."
  }

  # No tailnet: SSH through the tunnel, build token only.
  assert {
    condition     = module.gateway["cacme0"].ssh_hostname == "cacme0-ssh.arcforge.space" && output.gateways["cacme0"].ssh_hostname == "cacme0-ssh.arcforge.space"
    error_message = "Customer host: SSH through its tunnel at <client id>-ssh."
  }
  assert {
    condition     = cloudflare_zero_trust_access_service_token.build[0].name == "Arc Forge gateway build (customers)" && cloudflare_zero_trust_access_service_token.build[0].duration == "2160h"
    error_message = "One shared build service token, 90 days (code-mint limit)."
  }

  # Support access only with the customer's grant.
  assert {
    condition     = output.gateways["czed00"].support_open == true && output.gateways["cacme0"].support_open == false
    error_message = "Support opens only for a customer file with a running grant."
  }

  # Host
  assert {
    condition     = module.gateway["czed00"].host == "prod-gw-czed00-01" && module.gateway["cacme0"].host == "prod-gw-cacme0-02"
    error_message = "Host label <env>-<role>-<client id>-<instance>."
  }
}

# A phone block adds the voice host on the box's own tunnel, and only then
# (docs/plans/customer-phone-numbers.md).
run "a_phone_block_adds_the_voice_host" {
  command = plan

  variables {
    customers_dir      = "tests/fixtures/phone"
    shared_state_boxes = ["cphn00"]
  }

  assert {
    condition     = module.gateway["cphn00"].voice_hostname == "cphn00-voice.arcforge.space" && output.gateways["cphn00"].voice_hostname == "cphn00-voice.arcforge.space"
    error_message = "A box with a phone block gets <box id>-voice."
  }
}

run "no_phone_block_no_voice_host" {
  command = plan

  assert {
    condition     = module.gateway["cacme0"].voice_hostname == "" && output.gateways["cacme0"].voice_hostname == ""
    error_message = "A box without a phone block has no voice host."
  }
}

# One state for each box: the shared state plans only the boxes its list
# names. czed00 is then a box with its own state (tests/state).
run "the_shared_state_plans_only_its_named_boxes" {
  command = plan

  variables {
    shared_state_boxes = ["cacme0"]
  }

  assert {
    condition     = keys(module.gateway) == ["cacme0"] && keys(output.gateways) == ["cacme0"]
    error_message = "A box that is not named for the shared state is not planned in it."
  }

  assert {
    condition     = length(cloudflare_zero_trust_access_group.support[0].include) == 1 && output.build_service_token != null
    error_message = "The shared state keeps the support group, for every file, and the build token."
  }
}

run "login_not_built_yet_is_refused" {
  command = plan

  module {
    source = "../modules/customer-gateway"
  }

  variables {
    client_id              = "cacme0"
    login                  = "google"
    staff_emails           = ["ann@acme.example"]
    agent_name             = "Acme"
    support_group_id       = "grp-support"
    account_id             = "acct0000000000000000000000000000"
    zone_id                = "zone0000000000000000000000000000"
    zone_name              = "arcforge.space"
    team_name              = "arcforgelabs"
    identity_provider_id   = "idp-google"
    build_service_token_id = "svc-token-build"
  }

  expect_failures = [var.login]
}

run "file_name_must_match" {
  command = plan

  variables {
    customers_dir = "tests/fixtures/bad-name"
  }

  expect_failures = [check.file_names]
}

run "arcforge_login_is_accepted" {
  command = plan

  module {
    source = "../modules/customer-gateway"
  }

  variables {
    client_id              = "cacme0"
    login                  = "arcforge"
    agent_name             = "Acme"
    support_group_id       = "grp-support"
    account_id             = "acct0000000000000000000000000000"
    zone_id                = "zone0000000000000000000000000000"
    zone_name              = "arcforge.space"
    team_name              = "arcforgelabs"
    identity_provider_id   = "idp-arcforge"
    build_service_token_id = "svc-token-build"
  }

  assert {
    condition     = output.hostname == "cacme0.arcforge.space" && output.backup_bucket == "cacme0-gw-backups"
    error_message = "An arcforge customer remains accepted with the unchanged public edge outputs."
  }
  assert {
    condition     = output.access_app_id != null
    error_message = "An arcforge customer gets its Access app."
  }
}

run "arcforge_login_with_staff_addresses_is_refused" {
  command = plan

  module {
    source = "../modules/customer-gateway"
  }

  variables {
    client_id              = "cacme0"
    login                  = "arcforge"
    staff_emails           = ["ann@acme.example"]
    agent_name             = "Acme"
    support_group_id       = "grp-support"
    account_id             = "acct0000000000000000000000000000"
    zone_id                = "zone0000000000000000000000000000"
    zone_name              = "arcforge.space"
    team_name              = "arcforgelabs"
    identity_provider_id   = "idp-arcforge"
    build_service_token_id = "svc-token-build"
  }

  expect_failures = [var.staff_emails]
}

run "client_name_as_id_is_refused" {
  command = plan

  module {
    source = "../modules/customer-gateway"
  }

  variables {
    client_id              = "acmedental"
    login                  = "email_code"
    staff_emails           = ["ann@acme.example"]
    agent_name             = "Acme"
    support_group_id       = "grp-support"
    account_id             = "acct0000000000000000000000000000"
    zone_id                = "zone0000000000000000000000000000"
    zone_name              = "arcforge.space"
    team_name              = "arcforgelabs"
    identity_provider_id   = "idp-otp"
    build_service_token_id = "svc-token-build"
  }

  expect_failures = [var.client_id]
}

run "display_name_is_required" {
  command = plan

  variables {
    customers_dir = "tests/fixtures/no-display-name"
  }

  expect_failures = [check.file_names]
}

run "grant_without_who_and_record_is_refused" {
  command = plan

  variables {
    customers_dir = "tests/fixtures/bad-grant"
  }

  expect_failures = [check.support_grants]

  # A check only warns, so the grant itself must stay closed.
  assert {
    condition     = module.gateway["cacme0"].support_ssh_expiry == ""
    error_message = "A grant without granted_by and record must not open support access."
  }
}

# Version 2 (many boxes per account): a box per entry, keyed by the box ID.
run "version_2_file_plans_one_gateway_per_box" {
  command = plan

  variables {
    customers_dir = "tests/fixtures/two-boxes"
  }

  assert {
    condition     = toset(keys(module.gateway)) == toset(["cacme0", "cqrs00", "b4x9tz"])
    error_message = "One Gateway per box: a version 1 file is one box, a version 2 file one per entry."
  }

  # A version 1 file names the same things as before version 2.
  assert {
    condition     = module.gateway["cacme0"].host == "prod-gw-cacme0-02" && module.gateway["cacme0"].hostname == "cacme0.arcforge.space" && module.gateway["cacme0"].backup_bucket == "cacme0-gw-backups"
    error_message = "A version 1 file keeps its names."
  }
  assert {
    condition     = module.gateway["cacme0"].box_id == "cacme0" && module.gateway["cacme0"].account == "cacme0"
    error_message = "A version 1 file is one box that keeps the client ID."
  }

  # The first box keeps the client ID; a b box takes its own names.
  assert {
    condition     = module.gateway["cqrs00"].host == "prod-gw-cqrs00-01" && module.gateway["cqrs00"].hostname == "cqrs00.arcforge.space"
    error_message = "The first box keeps the client ID."
  }
  assert {
    condition = (
      module.gateway["b4x9tz"].host == "prod-gw-b4x9tz-02" &&
      module.gateway["b4x9tz"].hostname == "b4x9tz.arcforge.space" &&
      module.gateway["b4x9tz"].widget_hostname == "b4x9tz-widgets.arcforge.space" &&
      module.gateway["b4x9tz"].ssh_hostname == "b4x9tz-ssh.arcforge.space" &&
      module.gateway["b4x9tz"].backup_bucket == "b4x9tz-gw-backups"
    )
    error_message = "A b box: every name takes the box ID."
  }
  assert {
    condition     = output.gateways["b4x9tz"].account == "cqrs00" && output.gateways["cqrs00"].account == "cqrs00" && output.gateways["cacme0"].account == "cacme0"
    error_message = "The gateways output names each box's account."
  }

  # A grant is per box.
  assert {
    condition     = output.gateways["b4x9tz"].support_open == true && output.gateways["cqrs00"].support_open == false
    error_message = "Support access opens only on the box that has the grant."
  }
}

run "box_id_in_two_files_is_refused" {
  command = plan

  variables {
    customers_dir = "tests/fixtures/box-id-twice"
  }

  expect_failures = [check.box_ids]
}

run "box_field_at_the_top_of_a_version_2_file_is_refused" {
  command = plan

  variables {
    customers_dir = "tests/fixtures/top-level-box-field"
  }

  expect_failures = [check.box_ids]
}

run "another_accounts_client_id_as_box_id_is_refused" {
  command = plan

  module {
    source = "../modules/customer-gateway"
  }

  variables {
    client_id              = "cqrs00"
    box_id                 = "cacme0"
    login                  = "arcforge"
    agent_name             = "Acme"
    support_group_id       = "grp-support"
    account_id             = "acct0000000000000000000000000000"
    zone_id                = "zone0000000000000000000000000000"
    zone_name              = "arcforge.space"
    team_name              = "arcforgelabs"
    identity_provider_id   = "idp-arcforge"
    build_service_token_id = "svc-token-build"
  }

  expect_failures = [var.box_id]
}

# A file written by the order runner (platform-order-runner emit): double-
# quoted values and an order field per box. It plans like any version 2 file.
run "order_runner_file" {
  command = plan

  variables {
    customers_dir = "tests/fixtures/runner-file"
  }

  assert {
    condition     = toset(keys(module.gateway)) == toset(["c7k2mq", "b4x9tz"]) && module.gateway["b4x9tz"].account == "c7k2mq"
    error_message = "A runner-written file plans one Gateway per box of its account."
  }
}

# modules/customer-gateway builds only the Linode host. A build type with no
# module of its own is refused, so a catalogue entry cannot build a box that
# has no code.
run "an_unknown_build_type_is_refused" {
  command = plan

  module {
    source = "../modules/customer-gateway"
  }

  variables {
    client_id              = "c7k2mq"
    login                  = "arcforge"
    agent_name             = "Acme"
    build                  = "metal"
    support_group_id       = "grp-support"
    account_id             = "acct0000000000000000000000000000"
    zone_id                = "zone0000000000000000000000000000"
    zone_name              = "arcforge.space"
    team_name              = "arcforgelabs"
    identity_provider_id   = "idp-arcforge"
    build_service_token_id = "svc-token-build"
  }

  expect_failures = [var.build]
}

run "connect_a_computer_with_warp" {
  command = plan

  assert {
    condition     = cloudflare_zero_trust_access_application.warp_enrol[0].type == "warp" && one(cloudflare_zero_trust_access_policy.warp_enrol[0].include).login_method.id == "idp-arcforge"
    error_message = "A computer enrols in WARP only with an Arc Forge login."
  }
  assert {
    condition = toset([for i in cloudflare_zero_trust_device_default_profile.warp[0].include : i.host]) == toset([
      "*.arcforge.space", "accounts.arcforge.au", "arcforgelabs.cloudflareaccess.com",
    ])
    error_message = "Only the boxes, the sign-in host and the Access team domain go through WARP."
  }
  assert {
    condition     = !cloudflare_zero_trust_gateway_logging.warp[0].settings_by_rule_type.dns.log_all && !cloudflare_zero_trust_gateway_logging.warp[0].settings_by_rule_type.dns.log_blocks
    error_message = "No record of a customer computer's DNS lookups."
  }
}

run "retired_test_bucket_is_kept_without_a_gateway" {
  command = plan
  assert {
    condition = (length(cloudflare_r2_bucket.retired_c0test) == 1 &&
      cloudflare_r2_bucket.retired_c0test[0].name == "c0test-gw-backups" &&
    !contains(keys(module.gateway), "c0test"))
    error_message = "Keep the retired test bucket without a c0test Gateway."
  }
}

run "support_ssh_pilot_owns_only_the_named_lookup" {
  command = plan

  variables {
    customers_dir           = "tests/fixtures/support-ssh"
    support_ssh_roster_file = "tests/fixtures/support-ssh/support-ssh.json"
  }

  assert {
    condition = (
      keys(random_bytes.support_ssh_lookup) == ["b4x9tz"] &&
      one(nonsensitive(cloudflare_zero_trust_access_group.ssh_support[0].include)).email.email == "disabled@support-ssh.invalid" &&
      cloudflare_workers_custom_domain.support_ssh[0].hostname == "support-ssh-auth.arcforge.space"
    )
    error_message = "An empty pilot roster denies staff at the edge and creates a lookup credential for the selected box only."
  }
}

run "support_ssh_group_includes_the_privately_supplied_member" {
  command = plan

  variables {
    customers_dir           = "tests/fixtures/support-ssh"
    support_ssh_roster_file = "tests/fixtures/support-ssh/support-ssh.json"
    support_ssh_members     = [format("%s@%s", "synthetic-operator", "arcforge.au")]
  }

  assert {
    condition = (
      one(nonsensitive(cloudflare_zero_trust_access_group.ssh_support[0].include)).email.email == one(var.support_ssh_members) &&
      one([for binding in cloudflare_workers_script.support_ssh[0].bindings : binding.type if binding.name == "MEMBERS"]) == "secret_text"
    )
    error_message = "The edge group uses the member supplied through the private input and the Worker stores membership as a secret."
  }
}
