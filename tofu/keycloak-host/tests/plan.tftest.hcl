# Plans the stack against fake providers: no credential, no network. Run
# from tofu/keycloak-host:
#   tofu init -backend=false && tofu test
# It proves what the stack asks for, not that the providers accept it.

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "zone0000000000000000000000000000" }
  }
  mock_data "cloudflare_account_api_token_permission_groups_list" {
    defaults = { result = [{ id = "pg-r2-write", name = "Workers R2 Storage Bucket Item Write", category = "R2", is_selectable = true, scopes = ["com.cloudflare.edge.r2.bucket"] }] }
  }
  mock_resource "cloudflare_zero_trust_tunnel_cloudflared" {
    defaults = { id = "11111111-2222-3333-4444-555555555555" }
  }
}

mock_provider "linode" {
  mock_resource "linode_firewall" {
    defaults = { id = "212351051" }
  }
}

mock_provider "random" {
  mock_resource "random_bytes" {
    defaults = { base64 = "QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVphYmNkZWY=" }
  }
}

mock_provider "tailscale" {}

variables {
  state_passphrase       = "test-passphrase-that-is-long-enough-000"
  linode_token           = "test"
  tailscale_oauth_client = "tskey-client-kTEST-notreal"
  gateway_ssh_public_key = "ssh-ed25519 AAAATEST operator"
}

run "primary_and_idle_peer_in_sydney_closed_to_the_internet" {
  command = plan

  assert {
    condition     = linode_instance.keycloak.label == "prod-keycloak" && linode_instance.keycloak.region == "ap-southeast" && linode_instance.keycloak.type == "g6-standard-2"
    error_message = "Keycloak gets its own Linode 4GB in Sydney."
  }

  assert {
    condition     = linode_instance.keycloak.image == "linode/ubuntu26.04" && strcontains(base64decode(linode_instance.keycloak.metadata[0].user_data), "ubuntu resolute main")
    error_message = "The box runs the latest Ubuntu LTS, 26.04, with packages for that release."
  }

  assert {
    condition     = linode_firewall.keycloak.inbound_policy == "DROP" && length(linode_firewall.keycloak.inbound) == 0 && tostring(linode_instance.keycloak.firewall_id) == "212351051"
    error_message = "The firewall drops every inbound packet and is attached when the box is made."
  }

  assert {
    condition     = linode_instance.keycloak.authorized_keys == tolist(["ssh-ed25519 AAAATEST operator"])
    error_message = "The operator key is the only SSH key."
  }

  assert {
    condition     = tailscale_tailnet_key.join.tags == toset(["tag:keycloak"]) && !tailscale_tailnet_key.join.reusable && tailscale_tailnet_key.join.expiry == 3600
    error_message = "The box joins the tailnet once, as tag:keycloak only."
  }

  assert {
    condition     = strcontains(base64decode(linode_instance.keycloak.metadata[0].user_data), "--advertise-tags=tag:keycloak") && !strcontains(base64decode(linode_instance.keycloak.metadata[0].user_data), "--ssh")
    error_message = "First boot joins as tag:keycloak with Tailscale SSH off (security#11)."
  }

  assert {
    condition = alltrue([for peer in linode_instance.peer : (
      peer.label == "prod-keycloak-2" && peer.region == linode_instance.keycloak.region &&
      peer.type == linode_instance.keycloak.type && peer.firewall_id == linode_instance.keycloak.firewall_id &&
      peer.authorized_keys == linode_instance.keycloak.authorized_keys && !peer.backups_enabled
    )]) && length(linode_instance.peer) == 1
    error_message = "Production gets one idle peer in Sydney under the existing firewall and SSH access."
  }

  assert {
    condition = alltrue([for key in tailscale_tailnet_key.peer : (
      !key.reusable && !key.ephemeral && key.preauthorized && key.expiry == 3600 &&
      key.tags == toset(["tag:keycloak"]) && key.recreate_if_invalid == "never"
    )]) && length(tailscale_tailnet_key.peer) == 1
    error_message = "The peer has a dedicated one-time production enrollment key."
  }
}

run "drill_uses_only_its_single_host" {
  command = plan

  variables {
    label = "prod-keycloak-drill"
  }

  assert {
    condition     = length(linode_instance.peer) == 0 && length(tailscale_tailnet_key.peer) == 0
    error_message = "The drill must not request production peer resources."
  }
}

run "only_sign_in_paths_are_public" {
  command = plan

  assert {
    condition     = [for r in cloudflare_zero_trust_tunnel_cloudflared_config.keycloak.config.ingress : r.path if r.hostname == "accounts.arcforge.au"] == ["^/realms/arcforge/", "^/resources/"]
    error_message = "Only the arcforge realm and /resources/ reach Keycloak through the tunnel; the master realm does not."
  }

  assert {
    condition     = cloudflare_zero_trust_tunnel_cloudflared_config.keycloak.config.ingress[length(cloudflare_zero_trust_tunnel_cloudflared_config.keycloak.config.ingress) - 1].service == "http_status:404"
    error_message = "Every other path, /admin/ included, is a 404 at the edge."
  }

  assert {
    condition     = cloudflare_dns_record.accounts.name == "accounts.arcforge.au" && cloudflare_dns_record.accounts.content == "11111111-2222-3333-4444-555555555555.cfargotunnel.com" && cloudflare_dns_record.accounts.proxied
    error_message = "accounts.arcforge.au points at the tunnel, proxied."
  }
}

run "address_must_be_in_the_zone" {
  command = plan

  variables {
    hostname = "https://accounts.arcforge.au"
  }

  expect_failures = [var.hostname]
}

run "admin_api_route_is_two_paths_behind_a_service_token" {
  command = plan

  assert {
    condition = [for r in cloudflare_zero_trust_tunnel_cloudflared_config.keycloak.config.ingress : r.path if r.hostname == "accounts-admin.arcforge.au"] == [
      "^/admin/realms/arcforge/organizations(/|$)",
      "^/admin/realms/arcforge/users/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/role-mappings/realm(/available)?$",
    ]
    error_message = "The admin host carries the arcforge Organizations API and a person's realm role mappings only."
  }

  # The role mapping path lets through nothing else of a person.
  assert {
    condition = alltrue([for path in [
      "/admin/realms/arcforge/users/0b6c4a52-6b0e-4a39-9d0e-0f3c1b2a4d5e/role-mappings/realm",
      "/admin/realms/arcforge/users/0b6c4a52-6b0e-4a39-9d0e-0f3c1b2a4d5e/role-mappings/realm/available",
    ] : anytrue([for p in local.admin_api_paths : can(regex(p, path))])])
    error_message = "The console must reach a person's realm role mappings."
  }

  assert {
    condition = !anytrue(flatten([for path in [
      "/admin/realms/arcforge/users",
      "/admin/realms/arcforge/users/0b6c4a52-6b0e-4a39-9d0e-0f3c1b2a4d5e",
      "/admin/realms/arcforge/users/0b6c4a52-6b0e-4a39-9d0e-0f3c1b2a4d5e/reset-password",
      "/admin/realms/arcforge/users/0b6c4a52-6b0e-4a39-9d0e-0f3c1b2a4d5e/credentials",
      "/admin/realms/arcforge/users/0b6c4a52-6b0e-4a39-9d0e-0f3c1b2a4d5e/role-mappings",
      "/admin/realms/arcforge/users/0b6c4a52-6b0e-4a39-9d0e-0f3c1b2a4d5e/role-mappings/clients/x",
      "/admin/realms/arcforge/users/0b6c4a52-6b0e-4a39-9d0e-0f3c1b2a4d5e/role-mappings/realm/composite",
      "/admin/realms/arcforge/users/../roles/role-mappings/realm",
      "/admin/realms/master/users/0b6c4a52-6b0e-4a39-9d0e-0f3c1b2a4d5e/role-mappings/realm",
      "/admin/realms/arcforge/roles",
    ] : [for p in local.admin_api_paths : can(regex(p, path))]]))
    error_message = "No other user path, no roles path and no other realm."
  }

  assert {
    condition     = alltrue([for r in cloudflare_zero_trust_tunnel_cloudflared_config.keycloak.config.ingress : r.origin_request.access.required if r.hostname == "accounts-admin.arcforge.au"])
    error_message = "cloudflared refuses an admin API request without a valid Access token."
  }

  assert {
    condition     = cloudflare_zero_trust_access_application.admin_api[0].domain == "accounts-admin.arcforge.au" && cloudflare_zero_trust_access_policy.console[0].decision == "non_identity" && length(cloudflare_zero_trust_access_policy.console[0].include) == 1
    error_message = "Only the console's service token opens the admin host."
  }

  assert {
    condition     = cloudflare_zero_trust_tunnel_cloudflared_config.keycloak.config.ingress[length(cloudflare_zero_trust_tunnel_cloudflared_config.keycloak.config.ingress) - 1].service == "http_status:404"
    error_message = "Everything else still gets a 404."
  }
}

run "admin_api_route_can_be_off" {
  command = plan

  variables {
    admin_api_hostname = ""
  }

  assert {
    condition     = length(cloudflare_zero_trust_access_application.admin_api) == 0 && length([for r in cloudflare_zero_trust_tunnel_cloudflared_config.keycloak.config.ingress : r if try(r.hostname, null) == ""]) == 0
    error_message = "No admin host, no Access app, no route."
  }
}

run "ses_mail_records_on_child_names_of_the_sign_in_host" {
  command = plan

  assert {
    condition     = length(cloudflare_dns_record.ses_dkim) == 3 && cloudflare_dns_record.ses_dkim[2].name == "xx33mioige4lnetkjd4phhclgiktudai._domainkey.accounts.arcforge.au" && cloudflare_dns_record.ses_dkim[2].content == "xx33mioige4lnetkjd4phhclgiktudai.dkim.amazonses.com" && !cloudflare_dns_record.ses_dkim[0].proxied
    error_message = "Three seal key aliases on child names of the sign-in host, not proxied."
  }

  assert {
    condition     = cloudflare_dns_record.ses_bounce_mx[0].name == "bounce.accounts.arcforge.au" && cloudflare_dns_record.ses_bounce_mx[0].content == "feedback-smtp.ap-southeast-2.amazonses.com" && strcontains(cloudflare_dns_record.ses_bounce_spf[0].content, "include:amazonses.com -all")
    error_message = "Bounces return to bounce.<sign-in host> in Sydney, with its own sender record."
  }
}

run "no_dkim_tokens_no_mail_records" {
  command = plan

  variables {
    ses_dkim_tokens = []
  }

  assert {
    condition     = length(cloudflare_dns_record.ses_dkim) == 0 && length(cloudflare_dns_record.ses_bounce_mx) == 0 && length(cloudflare_dns_record.ses_bounce_spf) == 0
    error_message = "With no tokens the stack adds no mail record."
  }
}

run "connector_token_uses_the_saved_tunnel_secret" {
  command = apply

  assert {
    condition = jsondecode(base64decode(output.host_secrets.tunnel_token)) == {
      a = var.account_id
      t = cloudflare_zero_trust_tunnel_cloudflared.keycloak.id
      s = cloudflare_zero_trust_tunnel_cloudflared.keycloak.tunnel_secret
    }
    error_message = "The connector token must carry the same account, tunnel ID and secret used by Cloudflare."
  }
}
