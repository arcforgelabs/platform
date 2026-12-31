# Shared security boundary. Fake providers only: no credentials or paid resources.
mock_provider "cloudflare" {
  mock_resource "cloudflare_zero_trust_tunnel_cloudflared" {
    defaults = { id = "11111111-2222-3333-4444-555555555555" }
  }
  mock_resource "cloudflare_zero_trust_access_application" {
    defaults = { aud = "aud-tag-for-test" }
  }
}
variables {
  name                 = "cacme0"
  hostname             = "cacme0.arcforge.space"
  widget_hostname      = "cacme0-widgets.arcforge.space"
  tunnel_name          = "cacme0-gw"
  backup_bucket        = "cacme0-gw-backups"
  dns_comment          = "cacme0 OpenClaw, tofu/customers"
  staff_emails         = ["ann@acme.example"]
  support_group_id     = "grp-support"
  account_id           = "acct0000000000000000000000000000"
  zone_id              = "zone0000000000000000000000000000"
  team_name            = "arcforgelabs"
  identity_provider_id = "idp-otp"
}

run "access_app_and_tunnel" {
  command = plan



  assert {
    condition = (
      cloudflare_zero_trust_access_application.gateway.type == "self_hosted" &&
      cloudflare_zero_trust_access_application.gateway.allowed_idps == toset(["idp-otp"]) &&
      cloudflare_zero_trust_access_application.gateway.auto_redirect_to_identity == true &&
      cloudflare_zero_trust_access_application.gateway.app_launcher_visible == false &&
      cloudflare_zero_trust_access_application.gateway.http_only_cookie_attribute == true
    )
    error_message = "Access app: one login method, instant authentication, launcher hidden, HttpOnly cookies."
  }
  assert {
    condition     = cloudflare_zero_trust_access_application.gateway.allow_authenticate_via_warp == false
    error_message = "WARP sign-in stays off unless the caller opts in (allow_warp)."
  }
  assert {
    condition     = cloudflare_zero_trust_access_policy.staff.session_duration == "24h" && cloudflare_zero_trust_access_policy.support.session_duration == "8h"
    error_message = "Staff 24 h, support 8 h."
  }
  assert {
    condition     = cloudflare_zero_trust_tunnel_cloudflared.gateway.name == "cacme0-gw" && cloudflare_zero_trust_tunnel_cloudflared.gateway.config_src == "cloudflare"
    error_message = "Remotely managed tunnel <client id>-gw."
  }
  assert {
    condition = (
      length(cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress) == 3 &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[0].service == "http://localhost:18789" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[0].origin_request.access.required == true &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[0].origin_request.access.team_name == "arcforgelabs" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[0].origin_request.access.aud_tag == tolist(["aud-tag-for-test"]) &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[0].hostname == "cacme0.arcforge.space" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[1].hostname == "cacme0-widgets.arcforge.space" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[1].service == "http://localhost:18790" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[1].origin_request == null &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[2].service == "http_status:404"
    )
    error_message = "Ingress: Access-checked Gateway, widgets with no Access, 404 catch-all."
  }
  assert {
    condition     = alltrue([for r in cloudflare_dns_record.gateway : r.proxied && r.type == "CNAME"])
    error_message = "Two proxied CNAMEs."
  }
  assert {
    condition     = cloudflare_r2_bucket.backups.name == "cacme0-gw-backups" && cloudflare_r2_bucket.backups.location == "oc"
    error_message = "Private bucket in Oceania."
  }

}

run "empty_staff_is_refused" {
  command = plan

  variables {
    staff_emails = []
  }

  expect_failures = [cloudflare_zero_trust_access_group.staff]
}

run "shared_origin_is_refused" {
  command = plan
  variables {
    widget_hostname = "cacme0.arcforge.space"
  }
  expect_failures = [var.widget_hostname]
}

run "no_ssh_route_by_default" {
  command = plan
  assert {
    condition = (
      length(cloudflare_zero_trust_access_application.ssh) == 0 &&
      length(cloudflare_zero_trust_access_policy.build) == 0 &&
      length(cloudflare_dns_record.gateway) == 2
    )
    error_message = "Internal callers get no SSH route through the tunnel."
  }
}

run "ssh_route_for_build_and_support_certificates" {
  command = plan
  variables {
    ssh_hostname           = "cacme0-ssh.arcforge.space"
    build_service_token_id = "svc-token-build"
  }
  assert {
    condition     = cloudflare_zero_trust_access_application.ssh[0].domain == "cacme0-ssh.arcforge.space" && length(cloudflare_zero_trust_access_application.ssh[0].policies) == 2
    error_message = "SSH app on its own hostname: build token and support certificates. The host gates support shells."
  }
  assert {
    condition     = cloudflare_zero_trust_access_application.ssh[0].allowed_idps == toset(["idp-otp"])
    error_message = "The SSH app allows only the customer's one login method."
  }
  assert {
    condition     = cloudflare_zero_trust_access_policy.build[0].decision == "non_identity"
    error_message = "Build policy is a service-token (non-identity) policy."
  }
  assert {
    condition     = [for i in cloudflare_zero_trust_access_policy.build[0].include : i.service_token.token_id] == ["svc-token-build"]
    error_message = "Build policy admits only the build service token."
  }
  assert {
    condition = (
      length(cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress) == 4 &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[2].hostname == "cacme0-ssh.arcforge.space" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[2].service == "ssh://localhost:2222" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[3].service == "http_status:404"
    )
    error_message = "SSH ingress before the catch-all 404."
  }
  assert {
    condition     = contains(keys(cloudflare_dns_record.gateway), "cacme0-ssh.arcforge.space")
    error_message = "SSH hostname has its CNAME."
  }
}

run "ssh_route_without_service_token_is_refused" {
  command = plan
  variables {
    ssh_hostname = "cacme0-ssh.arcforge.space"
  }
  expect_failures = [cloudflare_zero_trust_access_policy.build]
}

run "ssh_route_on_ui_hostname_is_refused" {
  command = plan
  variables {
    ssh_hostname           = "cacme0.arcforge.space"
    build_service_token_id = "svc-token-build"
  }
  expect_failures = [var.ssh_hostname]
}

run "support_closed_without_a_grant" {
  command = plan
  assert {
    condition     = length(cloudflare_zero_trust_access_application.gateway.policies) == 1
    error_message = "No grant: only the customer's staff policy is on the UI app."
  }
}

run "support_open_while_the_grant_runs" {
  command = plan
  variables {
    ssh_hostname           = "cacme0-ssh.arcforge.space"
    build_service_token_id = "svc-token-build"
    support_until          = "2999-01-01T00:00:00Z"
  }
  assert {
    condition = (
      length(cloudflare_zero_trust_access_application.gateway.policies) == 1 &&
      length(cloudflare_zero_trust_access_application.ssh[0].policies) == 2 &&
      length(cloudflare_zero_trust_access_short_lived_certificate.ssh) == 1
    )
    error_message = "Open grant: support on the SSH app only (never the customer UI); SSH sessions get short-lived certificates."
  }
  assert {
    condition     = output.support_ssh_expiry == "29990101000000"
    error_message = "The host gets the grant end as an OpenSSH expiry-time."
  }
}

run "support_closed_after_the_grant_ends" {
  command = plan
  variables {
    ssh_hostname           = "cacme0-ssh.arcforge.space"
    build_service_token_id = "svc-token-build"
    support_until          = "2026-01-02T00:00:00Z"
  }
  assert {
    condition = (
      length(cloudflare_zero_trust_access_application.gateway.policies) == 1 &&
      length(cloudflare_zero_trust_access_application.ssh[0].policies) == 2
    )
    error_message = "Ended grant: no customer UI access; SSH still issues support certificates, gated by the host."
  }
  assert {
    condition     = output.support_ssh_expiry == ""
    error_message = "Ended grant: no support name on the host."
  }
}

run "named_support_uses_only_the_dedicated_ssh_app" {
  command = plan
  variables {
    ssh_hostname           = "b2w9fk-ssh.arcforge.space"
    build_service_token_id = "svc-token-build"
    ssh_named_support      = true
    ssh_support_email      = "operator@example.invalid"
  }
  assert {
    condition = (
      nonsensitive(one(cloudflare_zero_trust_access_policy.support.include).email.email) == "operator@example.invalid" &&
      length(cloudflare_zero_trust_access_application.gateway.policies) == 1 &&
      length(cloudflare_zero_trust_access_application.ssh[0].policies) == 2 &&
      cloudflare_zero_trust_access_policy.build[0].decision == "non_identity" &&
      output.support_ssh_expiry == ""
    )
    error_message = "The SSH policy allows the named support email, keeps the build route, and needs a host grant for shell access."
  }
}

run "named_support_without_a_sign_in_keeps_only_build_access" {
  command = plan
  variables {
    ssh_hostname           = "b2w9fk-ssh.arcforge.space"
    build_service_token_id = "svc-token-build"
    ssh_named_support      = true
  }
  assert {
    condition = (
      length(cloudflare_zero_trust_access_application.gateway.policies) == 1 &&
      length(cloudflare_zero_trust_access_application.ssh[0].policies) == 1 &&
      cloudflare_zero_trust_access_application.ssh[0].policies[0].precedence == 1 &&
      cloudflare_zero_trust_access_policy.build[0].decision == "non_identity"
    )
    error_message = "Without a configured identity, named support cannot attach human SSH access."
  }
}

run "named_support_cannot_open_the_ui" {
  command = plan
  variables {
    ssh_hostname           = "b2w9fk-ssh.arcforge.space"
    build_service_token_id = "svc-token-build"
    ssh_named_support      = true
    support_until          = "always"
  }
  expect_failures = [var.ssh_named_support]
}

run "internal_host_keeps_support" {
  command = plan
  variables {
    support_until = "always"
  }
  assert {
    condition     = length(cloudflare_zero_trust_access_application.gateway.policies) == 2
    error_message = "Internal hosts keep the support policy."
  }
}

run "token_built_in_code_with_a_tunnel_secret" {
  command = plan
  variables {
    token_from_secret = true
    tunnel_secret     = "QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVphYmNkZWY="
  }
  assert {
    condition     = length(data.cloudflare_zero_trust_tunnel_cloudflared_token.gateway) == 0
    error_message = "With a tunnel secret, a plan never reads the token from Cloudflare."
  }
  assert {
    condition = nonsensitive(jsondecode(base64decode(output.host_secrets.tunnel_token))) == {
      a = "acct0000000000000000000000000000"
      t = "11111111-2222-3333-4444-555555555555"
      s = "QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVphYmNkZWY="
    }
    error_message = "The token is Cloudflare's format: base64 of account, tunnel id and secret."
  }
}

run "short_tunnel_secret_is_refused" {
  command = plan
  variables {
    token_from_secret = true
    tunnel_secret     = "c2hvcnQ="
  }
  expect_failures = [var.tunnel_secret]
}

# An Arc Forge sign-in account: one claim rule, the account ID in the
# person's organization claim (customers/README.md, version 2).
run "account_claim_admits_the_account" {
  command = plan

  variables {
    staff_emails         = []
    account_claim        = "cqrs00"
    identity_provider_id = "idp-arcforge"
  }

  assert {
    condition = (
      length(cloudflare_zero_trust_access_group.staff.include) == 1 &&
      cloudflare_zero_trust_access_group.staff.include[0].oidc.claim_name == "organization" &&
      cloudflare_zero_trust_access_group.staff.include[0].oidc.claim_value == "cqrs00" &&
      cloudflare_zero_trust_access_group.staff.include[0].oidc.identity_provider_id == "idp-arcforge" &&
      cloudflare_zero_trust_access_group.staff.include[0].email == null
    )
    error_message = "One organization claim rule for the account, on the Arc Forge sign-in."
  }
}

run "account_claim_with_staff_addresses_is_refused" {
  command = plan

  variables {
    account_claim        = "cqrs00"
    identity_provider_id = "idp-arcforge"
  }

  expect_failures = [cloudflare_zero_trust_access_group.staff]
}

# Twilio voice route: its own DNS record, only /voice/ paths, to the plugin on
# loopback, and no Access app (Twilio cannot sign in; the plugin checks the
# Twilio signature).
run "voice_route" {
  command = plan

  variables {
    voice_hostname = "cacme0-voice.arcforge.space"
  }

  assert {
    condition     = contains(keys(cloudflare_dns_record.gateway), "cacme0-voice.arcforge.space")
    error_message = "The voice host has its DNS record on the tunnel."
  }
  assert {
    condition     = length([for r in cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress : r if r.hostname == "cacme0-voice.arcforge.space" && r.path == "^/voice/" && r.service == "http://localhost:3334"]) == 1
    error_message = "Only /voice/ paths of the voice host reach the plugin on loopback."
  }
  assert {
    condition     = cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[length(cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress) - 1].service == "http_status:404"
    error_message = "Every other request still ends at the 404 rule."
  }
}

run "no_voice_route_by_default" {
  command = plan

  assert {
    condition     = length([for r in cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress : r if try(strcontains(r.hostname, "-voice."), false)]) == 0
    error_message = "No voice route unless the caller asks for one."
  }
}

# HubSpot webhook route: its own DNS record, only the exact /hubspot/webhook
# path, to the Gateway on loopback, and no Access app (HubSpot cannot sign in;
# the HubSpot plugin checks the HubSpot v3 signature).
run "hooks_route" {
  command = plan

  variables {
    hooks_hostname = "cacme0-hooks.arcforge.space"
    hook_routes    = ["hubspot"]
  }

  assert {
    condition     = contains(keys(cloudflare_dns_record.gateway), "cacme0-hooks.arcforge.space")
    error_message = "The webhook host has its DNS record on the tunnel."
  }
  assert {
    condition     = length([for r in cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress : r if r.hostname == "cacme0-hooks.arcforge.space" && r.path == "^/hubspot/webhook$" && r.service == "http://localhost:18789"]) == 1
    error_message = "Only the exact HubSpot webhook path of the webhook host reaches the Gateway."
  }
  assert {
    condition     = length([for r in cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress : r if r.hostname == "cacme0-hooks.arcforge.space"]) == 1
    error_message = "The webhook host has no other route."
  }
  assert {
    condition     = cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[length(cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress) - 1].service == "http_status:404"
    error_message = "Every other request still ends at the 404 rule."
  }
}

run "no_hooks_route_by_default" {
  command = plan

  assert {
    condition     = length([for r in cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress : r if try(strcontains(r.hostname, "-hooks."), false)]) == 0
    error_message = "No webhook route unless the caller asks for one."
  }
}

# Every box has its hooks host, also with no webhook plugin on. The name alone
# is a DNS record only: no ingress rule names it, so every request to it ends
# at the 404 rule and reaches no service on the box.
run "hooks_host_without_routes_reaches_nothing" {
  command = plan

  variables {
    hooks_hostname = "cacme0-hooks.arcforge.space"
  }

  assert {
    condition     = contains(keys(cloudflare_dns_record.gateway), "cacme0-hooks.arcforge.space") && cloudflare_dns_record.gateway["cacme0-hooks.arcforge.space"].proxied
    error_message = "The hooks host has its proxied DNS record on the tunnel."
  }
  assert {
    condition     = length([for r in cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress : r if r.hostname == "cacme0-hooks.arcforge.space"]) == 0
    error_message = "With no hook route, no ingress rule names the hooks host."
  }
  assert {
    condition     = length(cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress) == 3 && cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[2].service == "http_status:404" && cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress[2].hostname == null
    error_message = "The ingress list is the same as a box with no hooks host: UI, widgets, 404."
  }
  assert {
    condition     = cloudflare_zero_trust_access_application.gateway.domain == "cacme0.arcforge.space"
    error_message = "The hooks host is not on the UI Access app."
  }
}

# One exact path for each supplier plugin that is on (one host, one path per supplier).
run "one_exact_path_per_supplier" {
  command = plan

  variables {
    hooks_hostname = "cacme0-hooks.arcforge.space"
    hook_routes    = ["hubspot", "stripe"]
  }

  assert {
    condition     = [for r in cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress : r.path if r.hostname == "cacme0-hooks.arcforge.space"] == ["^/hubspot/webhook$", "^/stripe/webhook$"]
    error_message = "Each supplier gets only its exact webhook path."
  }
  assert {
    condition     = alltrue([for r in cloudflare_zero_trust_tunnel_cloudflared_config.gateway.config.ingress : r.service == "http://localhost:18789" && r.origin_request == null if r.hostname == "cacme0-hooks.arcforge.space"])
    error_message = "Each webhook path goes to the Gateway on loopback, with no other origin settings."
  }
}

run "a_hook_route_needs_the_hooks_host" {
  command = plan

  variables {
    hook_routes = ["hubspot"]
  }

  expect_failures = [var.hook_routes]
}

run "a_hook_route_is_one_supplier_name" {
  command = plan

  variables {
    hooks_hostname = "cacme0-hooks.arcforge.space"
    hook_routes    = [".*"]
  }

  expect_failures = [var.hook_routes]
}

run "a_hook_route_is_listed_once" {
  command = plan

  variables {
    hooks_hostname = "cacme0-hooks.arcforge.space"
    hook_routes    = ["hubspot", "hubspot"]
  }

  expect_failures = [var.hook_routes]
}

run "warp_sign_in_when_the_caller_opts_in" {
  command = plan

  variables {
    allow_warp = true
  }

  assert {
    condition     = cloudflare_zero_trust_access_application.gateway.allow_authenticate_via_warp == true
    error_message = "allow_warp lets a WARP-enrolled computer pass Access as its person."
  }
  assert {
    condition     = cloudflare_zero_trust_access_policy.staff.decision == "allow"
    error_message = "WARP sign-in works only with Allow or Block policies; the box policy must stay Allow."
  }
}

run "group_support_uses_a_separate_ssh_policy" {
  command = plan
  variables {
    account_claim          = "cacme0"
    staff_email_domain     = ""
    staff_emails           = []
    ssh_hostname           = "cacme0-ssh.arcforge.space"
    build_service_token_id = "svc-token-build"
    ssh_group_support      = true
    ssh_support_group      = { id = "grp-staff-ssh" }
  }
  assert {
    condition = (
      one(cloudflare_zero_trust_access_policy.ssh_support[0].include).group.id == "grp-staff-ssh" &&
      one(cloudflare_zero_trust_access_policy.support.include).group.id == "grp-support" &&
      length(cloudflare_zero_trust_access_application.ssh[0].policies) == 2 &&
      length(cloudflare_zero_trust_access_application.gateway.policies) == 1 &&
      cloudflare_zero_trust_access_policy.build[0].decision == "non_identity"
    )
    error_message = "Group support uses its own SSH policy and preserves the customer web and build lanes."
  }
}

run "group_support_cannot_attach_the_legacy_policy" {
  command = plan
  variables {
    account_claim          = "cacme0"
    staff_email_domain     = ""
    staff_emails           = []
    ssh_hostname           = "cacme0-ssh.arcforge.space"
    build_service_token_id = "svc-token-build"
    ssh_group_support      = true
  }
  assert {
    condition     = one(cloudflare_zero_trust_access_application.ssh[0].policies).precedence == 1
    error_message = "An unavailable group leaves only the build policy."
  }
}

run "reef_preserves_legacy_group_without_an_email_mark" {
  command = plan
  variables {
    name = one(regexall("inventory_hostname == 'prod-gw-([a-z0-9]+)-02'", file("../../../ansible/roles/openclaw-gateway/tasks/reef-backup-off.yml")))[0]
  }
  assert {
    condition     = !issensitive(cloudflare_zero_trust_access_policy.support.include) && one(cloudflare_zero_trust_access_policy.support.include).group.id == "grp-support"
    error_message = "Reef's existing group must not acquire the sensitivity of an unused email."
  }
}
