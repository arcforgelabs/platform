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
mock_provider "vultr" {
  mock_resource "vultr_bare_metal_server" {
    defaults = { id = "metal-0001", main_ip = "192.0.2.10" }
  }
  mock_resource "vultr_instance" {
    defaults = { id = "cloud-0001", main_ip = "192.0.2.20" }
  }
  mock_resource "vultr_firewall_group" {
    defaults = { id = "fwg-0001" }
  }
  mock_resource "vultr_block_storage" {
    defaults = { id = "blk-0001" }
  }
}

variables {
  support_ssh_roster_file = "tests/fixtures/support-ssh-disabled.json"
  state_passphrase        = "test-passphrase-that-is-long-enough-000"
  linode_token            = "test"
  tailscale_oauth_client  = "tskey-client-kTEST-notreal"
  gateway_ssh_public_key  = "ssh-ed25519 AAAATEST gateway"
  customers_dir           = "tests/fixtures/team-server"
  # These runs plan the shared state (the default workspace), so every
  # fixture box is named as a box of the shared state. tests/state plans the own
  # state of one box.
  shared_state_boxes = ["cacme0", "czed00", "cqrs00", "c7k2mq", "b4x9tz"]
}

# A team server: the order runner writes build for it. It is
# a customer box with the same names and edge, on one bare metal host with
# no tailnet. The standard box beside it stays a Linode.
run "team_server_box_is_one_bare_metal_host_with_the_customer_edge" {
  command = plan

  variables {
    customers_dir = "tests/fixtures/team-server"
  }

  assert {
    condition     = toset(keys(module.team_server)) == toset(["c7k2mq"]) && toset(keys(module.gateway)) == toset(["b4x9tz"])
    error_message = "Only the box with build team-server is a team server."
  }
  assert {
    condition = (
      module.team_server["c7k2mq"].host == "prod-gw-c7k2mq-01" &&
      module.team_server["c7k2mq"].hostname == "c7k2mq.arcforge.space" &&
      module.team_server["c7k2mq"].ssh_hostname == "c7k2mq-ssh.arcforge.space" &&
      module.team_server["c7k2mq"].backup_bucket == "c7k2mq-gw-backups" &&
      module.team_server["c7k2mq"].linode_id == null
    )
    error_message = "A team server takes the same names as any box of the account."
  }
  assert {
    condition     = toset(keys(output.gateways)) == toset(["c7k2mq", "b4x9tz"]) && output.gateways["c7k2mq"].account == "c7k2mq" && output.gateways["c7k2mq"].public_ips == ["192.0.2.10"]
    error_message = "The gateways output lists both kinds of box."
  }
  assert {
    condition     = output.gateways["c7k2mq"].server_id == "metal-0001" && output.gateways["b4x9tz"].server_id == null
    error_message = "Only the Vultr Team server exposes a bare-metal server ID."
  }
}

# Plan Team (catalogue team, build team-cloud): the same edge and names on one
# Vultr VX1 instance with a firewall group of no rules and one block volume
# for worktrees. The standard box beside it stays a Linode.
run "team_cloud_box_is_one_vultr_instance_with_a_worktree_volume" {
  command = plan

  variables {
    customers_dir = "tests/fixtures/team-cloud"
  }

  assert {
    condition     = toset(keys(module.team_cloud)) == toset(["c7k2mq"]) && toset(keys(module.gateway)) == toset(["b4x9tz"]) && length(module.team_server) == 0
    error_message = "Only the box with build team-cloud is a team cloud box."
  }
  assert {
    condition = (
      module.team_cloud["c7k2mq"].host == "prod-gw-c7k2mq-01" &&
      module.team_cloud["c7k2mq"].hostname == "c7k2mq.arcforge.space" &&
      module.team_cloud["c7k2mq"].backup_bucket == "c7k2mq-gw-backups" &&
      module.team_cloud["c7k2mq"].linode_id == null
    )
    error_message = "A team cloud box takes the same names as any box of the account."
  }
  assert {
    condition = (
      module.team_cloud["c7k2mq"].server_id == "cloud-0001" &&
      output.gateways["c7k2mq"].public_ips == ["192.0.2.20"] &&
      output.gateways["b4x9tz"].server_id == null
    )
    error_message = "The gateways output lists the cloud box beside the Linode."
  }
  assert {
    condition     = module.team_cloud["c7k2mq"].plan == "vx1-g-2c-8g-120s"
    error_message = "A team cloud box with no plan line is on the module's first plan."
  }
}

# A bigger Team size (platform#814): the order runner writes the box's plan
# line, and the host takes that plan (an in-place resize, Vultr up only).
run "team_cloud_box_takes_the_plan_of_its_file" {
  command = plan

  variables {
    customers_dir = "tests/fixtures/team-cloud-plus"
  }

  assert {
    condition     = module.team_cloud["c7k2mq"].plan == "vx1-g-4c-16g-240s"
    error_message = "The box's plan line is the host's Vultr plan."
  }
}

# Every box gets its <box id>-hooks host at build time, also with no webhook
# plugin on (the gateway-edge tests prove the host alone has no route to the
# box). hubspot: true only adds its path. hooks_host: false keeps a box built
# before the host as it is until its rollout.
run "every_box_has_a_hooks_host" {
  command = plan

  variables {
    customers_dir      = "tests/fixtures/hooks"
    shared_state_boxes = ["c7k2mq", "b4x9tz", "b5h3wq"]
  }

  assert {
    condition     = module.gateway["b4x9tz"].hooks_hostname == "b4x9tz-hooks.arcforge.space" && output.gateways["b4x9tz"].hooks_hostname == "b4x9tz-hooks.arcforge.space"
    error_message = "A box with no webhook plugin still gets <box id>-hooks."
  }
  assert {
    condition     = module.team_cloud["c7k2mq"].hooks_hostname == "c7k2mq-hooks.arcforge.space" && output.gateways["c7k2mq"].hooks_hostname == "c7k2mq-hooks.arcforge.space"
    error_message = "A HubSpot box keeps its <box id>-hooks host."
  }
  assert {
    condition     = module.gateway["b5h3wq"].hooks_hostname == "" && output.gateways["b5h3wq"].hooks_hostname == ""
    error_message = "hooks_host: false keeps an old box without the host until its rollout."
  }
}
