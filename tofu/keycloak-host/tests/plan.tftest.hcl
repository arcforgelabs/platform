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

mock_provider "tailscale" {}

variables {
  state_passphrase        = "test-passphrase-that-is-long-enough-000"
  linode_token            = "test"
  tailscale_oauth_client  = "tskey-client-kTEST-notreal"
  operator_ssh_public_key = "ssh-ed25519 AAAATEST operator"
}

run "one_small_box_in_sydney_closed_to_the_internet" {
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

run "backups_to_one_bucket_in_oceania" {
  command = plan

  assert {
    condition     = cloudflare_r2_bucket.backups.name == "prod-keycloak-backups" && cloudflare_r2_bucket.backups.location == "oc"
    error_message = "Database dumps go to the box's own bucket in Oceania."
  }

  assert {
    condition     = length(cloudflare_account_token.backups.policies) == 1 && strcontains(cloudflare_account_token.backups.policies[0].resources, "_default_prod-keycloak-backups")
    error_message = "The backup token reaches this one bucket only."
  }
}

run "address_must_be_in_the_zone" {
  command = plan

  variables {
    hostname = "https://accounts.arcforge.au"
  }

  expect_failures = [var.hostname]
}
