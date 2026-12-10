mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" }
  }
  mock_resource "cloudflare_zero_trust_tunnel_cloudflared" {
    defaults = { id = "11111111-2222-3333-4444-555555555555" }
  }
}

mock_provider "linode" {
  mock_resource "linode_firewall" {
    defaults = { id = "123" }
  }
  mock_resource "linode_instance" {
    defaults = { ipv4 = ["192.0.2.42"] }
  }
}

mock_provider "tls" {}
mock_provider "random" {}
mock_provider "tailscale" {}

variables {
  state_passphrase = "fixture-passphrase-with-32-characters"
}

run "no_resources_without_a_rehearsal_window" {
  command = plan

  assert {
    condition = (
      length(linode_instance.node) == 0 && length(linode_firewall.rehearsal) == 0 &&
      length(tailscale_tailnet_key.rehearsal) == 0 &&
      length(cloudflare_dns_record.rehearsal) == 0 && length(cloudflare_zero_trust_tunnel_cloudflared.rehearsal) == 0
    )
    error_message = "The inactive stack must have no rehearsal infrastructure."
  }
}

run "two_bounded_sydney_nodes_and_one_synthetic_tunnel" {
  command = apply

  variables {
    keycloak_rehearsal = {
      gateway_ssh_public_key = "ssh-ed25519 AAAAFixtureKey rehearsal"
      expires_at             = timeadd(timestamp(), "1h")
      run_id                 = "abcdef012345"
    }
  }

  assert {
    condition = toset(keys(linode_instance.node)) == toset(["a", "b"]) && alltrue([
      for suffix, node in linode_instance.node :
      node.label == "keycloak-ha-rehearsal-${suffix}" && node.region == "ap-southeast" &&
      node.type == "g6-standard-2" && !node.backups_enabled && !node.watchdog_enabled &&
      contains(node.tags, "keycloak-ha-rehearsal-abcdef012345") && tostring(node.firewall_id) == linode_firewall.rehearsal[suffix].id
    ])
    error_message = "The rehearsal may only create two Sydney 4 GB instances without paid backups."
  }

  assert {
    condition = alltrue([
      for suffix, firewall in linode_firewall.rehearsal :
      firewall.inbound_policy == "DROP" && length(firewall.inbound) == 0 &&
      tailscale_tailnet_key.rehearsal[suffix].ephemeral && !tailscale_tailnet_key.rehearsal[suffix].reusable &&
      tailscale_tailnet_key.rehearsal[suffix].preauthorized && tailscale_tailnet_key.rehearsal[suffix].expiry == 3600 &&
      tailscale_tailnet_key.rehearsal[suffix].tags == toset(["tag:keycloak-rehearsal"])
    ])
    error_message = "The cloud firewall drops all inbound traffic and one-time ephemeral keys enrol only rehearsal devices."
  }

  assert {
    condition = (
      cloudflare_dns_record.rehearsal[0].name == "keycloak-ha-rehearsal.arcforge.au" &&
      cloudflare_dns_record.rehearsal[0].proxied &&
      cloudflare_dns_record.rehearsal[0].content == "11111111-2222-3333-4444-555555555555.cfargotunnel.com" &&
      [for rule in cloudflare_zero_trust_tunnel_cloudflared_config.rehearsal[0].config.ingress : rule.path if rule.hostname != null] ==
      ["^/realms/rehearsal/", "^/resources/"] &&
      cloudflare_zero_trust_tunnel_cloudflared_config.rehearsal[0].config.ingress[2].service == "http_status:404"
    )
    error_message = "Only the synthetic realm and its assets are exposed. All other ingress must return 404."
  }
}

run "removal_clears_the_pair_and_the_tunnel" {
  command = plan

  assert {
    condition = (
      length(linode_instance.node) == 0 && length(linode_firewall.rehearsal) == 0 &&
      length(tailscale_tailnet_key.rehearsal) == 0 &&
      length(cloudflare_dns_record.rehearsal) == 0 && length(cloudflare_zero_trust_tunnel_cloudflared.rehearsal) == 0
    )
    error_message = "Removing the window must leave no active nodes or connector route."
  }
}

run "reject_expired_window" {
  command = plan

  variables {
    keycloak_rehearsal = {
      gateway_ssh_public_key = "ssh-ed25519 AAAAFixtureKey rehearsal"
      expires_at             = "2026-01-01T00:00:00Z"
      run_id                 = "abcdef012345"
    }
  }

  expect_failures = [linode_instance.node]
}
