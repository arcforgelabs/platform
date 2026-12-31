# Plans the stack against fake providers: no credential, no network. Run
# from tofu/chatwoot-host:
#   tofu init -backend=false && tofu test
# It proves what the stack asks for, not that the providers accept it.

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
  }
  mock_data "cloudflare_zero_trust_access_identity_providers" {
    defaults = { result = [
      { id = "idp-sign-in", type = "oidc", name = "Arc Forge sign-in", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
      { id = "idp-step-up", type = "oidc", name = "Arc Forge step-up", config = { apps_domain = null, attributes = null, auth_url = null, authorization_server_id = null, centrify_account = null, centrify_app_id = null, certs_url = null, claims = null, client_id = null, client_secret = null, conditional_access_enabled = null, directory_id = null, email_attribute_name = null, email_claim_name = null, enable_encryption = null, force_authn = null, header_attributes = null, idp_public_certs = null, issuer_url = null, login_page_auto_prompt = null, max_sso_url_length = null, okta_account = null, onelogin_account = null, ping_env_id = null, pkce_enabled = null, prompt = null, redirect_url = null, restrict_to_account_members = null, scopes = null, sign_request = null, sso_target_url = null, support_groups = null, token_url = null, use_login_hint = null }, read_only = false, saml_certificate_set = null, saml_certificate_set_id = null, scim_config = { enabled = null, identity_update_behavior = null, scim_base_url = null, seat_deprovision = null, secret = null, user_deprovision = null } },
    ] }
  }
  mock_data "cloudflare_zero_trust_tunnel_cloudflared_token" {
    defaults = { token = "eyJhIjoiZmFrZSJ9" }
  }
  mock_resource "cloudflare_zero_trust_tunnel_cloudflared" {
    defaults = { id = "11111111-2222-3333-4444-555555555555" }
  }
  mock_resource "cloudflare_zero_trust_access_application" {
    defaults = { aud = "aud0000000000000000000000000000000000000000000000000000000000000" }
  }
}

mock_provider "vultr" {}

mock_provider "tailscale" {
  mock_resource "tailscale_tailnet_key" {
    defaults = { key = "tskey-auth-kTEST-notreal" }
  }
}

# Plan mode leaves computed values unknown; these make the user data known.
override_resource {
  target = tailscale_tailnet_key.join
  values = { id = "k1", key = "tskey-auth-kTEST-notreal" }
}

override_resource {
  target = cloudflare_zero_trust_tunnel_cloudflared.chatwoot
  values = { id = "11111111-2222-3333-4444-555555555555" }
}

override_resource {
  target = cloudflare_zero_trust_access_application.chatwoot
  values = { aud = "aud0000000000000000000000000000000000000000000000000000000000000" }
}

override_data {
  target = data.cloudflare_zero_trust_tunnel_cloudflared_token.chatwoot
  values = { token = "eyJhIjoiZmFrZSJ9" }
}

variables {
  state_passphrase       = "synthetic-state-passphrase-32-characters"
  gateway_ssh_public_key = "ssh-ed25519 AAAATEST operator"
}

run "one_box_in_sydney_closed_to_the_internet" {
  command = plan

  assert {
    condition     = vultr_instance.chatwoot.label == "chatwoot-1" && vultr_instance.chatwoot.region == "syd" && vultr_instance.chatwoot.plan == "vc2-2c-4gb"
    error_message = "Chatwoot gets its own Vultr 2 vCPU, 4 GB box in Sydney (the approved US$24 a month)."
  }
  assert {
    condition     = vultr_instance.chatwoot.backups == "enabled" && vultr_instance.chatwoot.backups_schedule[0].type == "daily"
    error_message = "The tickets are only on this disk: daily backups."
  }
  assert {
    condition     = vultr_instance.chatwoot.firewall_group_id == vultr_firewall_group.chatwoot.id && vultr_instance.chatwoot.enable_ipv6 == false
    error_message = "The box sits behind its own firewall group, with no IPv6."
  }
  assert {
    condition     = vultr_instance.chatwoot.os_id == 2760 && strcontains(templatefile("cloud-init.yaml.tftpl", merge(local.first_boot, { authkey = "tskey-auth-kTEST", tunnel_token = "TOKEN" })), "ubuntu resolute main")
    error_message = "Ubuntu 26.04, with packages for that release."
  }
  assert {
    condition     = strcontains(templatefile("cloud-init.yaml.tftpl", merge(local.first_boot, { authkey = "tskey-auth-kTEST", tunnel_token = "TOKEN" })), "hook input priority 0; policy drop;") && strcontains(templatefile("cloud-init.yaml.tftpl", merge(local.first_boot, { authkey = "tskey-auth-kTEST", tunnel_token = "TOKEN" })), "iifname \"tailscale0\" tcp dport 22 accept")
    error_message = "First boot drops all new inbound traffic except SSH from the tailnet."
  }
  assert {
    condition     = strcontains(templatefile("cloud-init.yaml.tftpl", merge(local.first_boot, { authkey = "tskey-auth-kTEST", tunnel_token = "TOKEN" })), "ip daddr { 169.254.0.0/16, 100.64.0.0/10, 10.0.0.0/8 } ct state new drop") && strcontains(templatefile("cloud-init.yaml.tftpl", merge(local.first_boot, { authkey = "tskey-auth-kTEST", tunnel_token = "TOKEN" })), "ct state new ct status dnat drop") && strcontains(templatefile("cloud-init.yaml.tftpl", merge(local.first_boot, { authkey = "tskey-auth-kTEST", tunnel_token = "TOKEN" })), "ip daddr 169.254.169.254 meta skuid != 0 drop")
    error_message = "A container cannot read the metadata service (the tunnel token is in the user data) or reach the tailnet, no outside connection reaches a container through a published port, and only root on the host reads the metadata service."
  }
  assert {
    condition     = tailscale_tailnet_key.join.tags == toset(["tag:chatwoot"]) && !tailscale_tailnet_key.join.reusable && tailscale_tailnet_key.join.expiry == 3600
    error_message = "The box joins the tailnet once, as tag:chatwoot only."
  }
}

run "chatwoot_community_edition_on_loopback_only" {
  command = plan

  assert {
    condition     = strcontains(templatefile("cloud-init.yaml.tftpl", merge(local.first_boot, { authkey = "tskey-auth-kTEST", tunnel_token = "TOKEN" })), "image: chatwoot/chatwoot:v4.20.1-ce@sha256:")
    error_message = "The Community edition image, pinned by digest."
  }
  assert {
    condition     = length(regexall("(?m)^\\s+ports:", local.first_boot.compose)) == 1 && regexall("(?m)^[ ]+- \"?[0-9.:]*[0-9]+:[0-9]+\"?[ ]*$", local.first_boot.compose) == tolist(["      - \"127.0.0.1:3000:3000\""])
    error_message = "Only Rails is published, and only on loopback; PostgreSQL and Redis have no port."
  }
  assert {
    condition     = strcontains(templatefile("cloud-init.yaml.tftpl", merge(local.first_boot, { authkey = "tskey-auth-kTEST", tunnel_token = "TOKEN" })), "ENABLE_ACCOUNT_SIGNUP=false") && strcontains(templatefile("cloud-init.yaml.tftpl", merge(local.first_boot, { authkey = "tskey-auth-kTEST", tunnel_token = "TOKEN" })), "FRONTEND_URL=https://support.arcforge.au")
    error_message = "No self sign-up, and the staff address is the one Chatwoot knows."
  }
  assert {
    condition     = strcontains(local.first_boot.compose, "command: [\"sh\", \"-c\", \"exec redis-server --requirepass \\\"$$REDIS_PASSWORD\\\"\"]")
    error_message = "Redis takes its password from its environment, not from the compose file."
  }
}

run "staff_only_behind_access" {
  command = plan

  assert {
    condition     = cloudflare_zero_trust_access_application.chatwoot.domain == "support.arcforge.au" && cloudflare_zero_trust_access_application.chatwoot.allowed_idps == toset(["idp-sign-in"])
    error_message = "One Access app on the whole host name, through Arc Forge sign-in."
  }
  assert {
    condition = (
      var.staff_account == one(regexall("(?m)^ *internal_account_id *= *\"(c[0-9a-hjkmnp-tv-z]{5})\" *$", file("../keycloak/internal.tf")))[0] &&
      cloudflare_zero_trust_access_policy.staff.decision == "allow" &&
      length(cloudflare_zero_trust_access_policy.staff.include) == 1 &&
      one(cloudflare_zero_trust_access_policy.staff.include).oidc == {
        claim_name           = "organization"
        claim_value          = var.staff_account
        identity_provider_id = "idp-sign-in"
      }
    )
    error_message = "Only members of the Arc Forge account get in."
  }
  assert {
    condition = (
      length(cloudflare_zero_trust_tunnel_cloudflared_config.chatwoot.config.ingress) == 3 &&
      cloudflare_zero_trust_tunnel_cloudflared_config.chatwoot.config.ingress[0].path == local.widget_path_re &&
      cloudflare_zero_trust_tunnel_cloudflared_config.chatwoot.config.ingress[0].origin_request == null &&
      cloudflare_zero_trust_tunnel_cloudflared_config.chatwoot.config.ingress[1].path == null &&
      cloudflare_zero_trust_tunnel_cloudflared_config.chatwoot.config.ingress[1].origin_request.access.required &&
      cloudflare_zero_trust_tunnel_cloudflared_config.chatwoot.config.ingress[1].origin_request.access.aud_tag == tolist([cloudflare_zero_trust_access_application.chatwoot.aud]) &&
      cloudflare_zero_trust_tunnel_cloudflared_config.chatwoot.config.ingress[1].origin_request.access.team_name == "arcforgelabs" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.chatwoot.config.ingress[1].service == "http://127.0.0.1:3000" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.chatwoot.config.ingress[2].service == "http_status:404"
    )
    error_message = "Only the widget's paths skip the Access token; cloudflared checks it on every other path; any other host name gets a 404."
  }
  assert {
    condition = (
      cloudflare_zero_trust_access_policy.widget_public.decision == "bypass" &&
      toset([for d in cloudflare_zero_trust_access_application.widget.destinations : d.uri]) == toset([
        "support.arcforge.au/packs/js/sdk.js", "support.arcforge.au/widget", "support.arcforge.au/vite/assets",
        "support.arcforge.au/brand-assets", "support.arcforge.au/api/v1/widget", "support.arcforge.au/cable",
      ])
    )
    error_message = "Access lets through only the widget's paths."
  }
  assert {
    # The paths the widget asked for on a real Chatwoot 4.20.1 (README).
    condition = alltrue([for p in [
      "/packs/js/sdk.js", "/widget", "/vite/assets/widget-GE_QS1I2.js", "/vite/assets/useBranding-DSFJg_3.css",
      "/brand-assets/logo_thumbnail.svg", "/api/v1/widget/contact/set_user", "/api/v1/widget/messages",
      "/api/v1/widget/conversations/toggle_typing", "/cable",
    ] : can(regex(local.widget_path_re, p))])
    error_message = "The tunnel's widget rule takes every path the widget uses."
  }
  assert {
    condition = !anytrue([for p in [
      "/", "/app/accounts/1/conversations", "/api/v1/accounts/1/contacts", "/api/v1/profile", "/super_admin",
      "/installation/onboarding", "/auth/sign_in", "/rails/active_storage/blobs/x", "/widgets", "/widget/../app",
      "/api/v1/widget", "/vite/assets/../../app", "/cable/x", "/packs/js/sdk.json",
    ] : can(regex(local.widget_path_re, p))])
    error_message = "The agent app, its API, the admin pages and look-alike paths keep the Access check."
  }
  assert {
    condition     = cloudflare_dns_record.support.content == "11111111-2222-3333-4444-555555555555.cfargotunnel.com" && cloudflare_dns_record.support.proxied
    error_message = "support.arcforge.au points at the tunnel, through Cloudflare."
  }
}

run "no_sign_in_method_no_plan" {
  command = plan

  override_data {
    target = data.cloudflare_zero_trust_access_identity_providers.all
    values = { result = [] }
  }

  expect_failures = [cloudflare_zero_trust_access_policy.staff]
}

run "community_edition_only" {
  command = plan

  variables {
    chatwoot_image = "chatwoot/chatwoot:v4.20.1@sha256:49cf2b0dbbe5610417769bee15ae8a7d0474eab331ea8dbd9f3aae06d07b42cb"
  }

  expect_failures = [var.chatwoot_image]
}
