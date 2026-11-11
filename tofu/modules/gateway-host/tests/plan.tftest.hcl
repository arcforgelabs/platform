mock_provider "linode" {
  mock_resource "linode_firewall" {
    defaults = { id = "212351051" }
  }
}
mock_provider "tailscale" {
  mock_resource "tailscale_tailnet_key" {
    defaults = { key = "tskey-auth-synthetic-bootstrap" }
  }
}
variables {
  hostname               = "prod-gw-cacme0-01"
  tags                   = ["customer", "env:prod", "role:gw", "client:cacme0"]
  tunnel_token           = "eyJhIjoic3ludGhldGljLXR1bm5lbC10b2tlbiJ9"
  gateway_ssh_public_key = "ssh-ed25519 AAAATEST gateway"
}
run "customer_host_contract" {
  command = plan
  # platform#986: a customer host never installs Tailscale or joins the
  # tailnet; the tunnel starts at first boot and is the only way in.
  assert {
    condition = (
      length(tailscale_tailnet_key.join) == 0 &&
      !strcontains(base64decode(linode_instance.gateway.metadata[0].user_data), "tailscale up") &&
      !strcontains(base64decode(linode_instance.gateway.metadata[0].user_data), "pkgs.tailscale.com") &&
      strcontains(base64decode(linode_instance.gateway.metadata[0].user_data), "path: /etc/cloudflared/token") &&
      strcontains(base64decode(linode_instance.gateway.metadata[0].user_data), "systemctl enable --now cloudflared.service")
    )
    error_message = "Customer host: no Tailscale, tunnel up at first boot."
  }
  # The user data holds the tunnel token: only root may reach the metadata
  # service, and the guard is on before cloudflared or apt runs.
  assert {
    condition = (
      [for f in yamldecode(base64decode(linode_instance.gateway.metadata[0].user_data)).write_files :
      f.content if f.path == "/etc/arcforge/metadata-guard.nft"] == ["${trimspace(file("metadata-guard.nft"))}\n"] &&
      length([for f in yamldecode(base64decode(linode_instance.gateway.metadata[0].user_data)).write_files :
      f if f.path == "/etc/systemd/system/arcforge-metadata-guard.service" && strcontains(f.content, "ExecStart=/usr/sbin/nft -f /etc/arcforge/metadata-guard.nft")]) == 1 &&
      length(split("apt-get update\n      apt-get install -y cloudflared",
      split("systemctl enable --now arcforge-metadata-guard.service", base64decode(linode_instance.gateway.metadata[0].user_data))[1])) == 2 &&
      length(split("systemctl enable --now cloudflared.service",
      split("systemctl enable --now arcforge-metadata-guard.service", base64decode(linode_instance.gateway.metadata[0].user_data))[1])) == 2
    )
    error_message = "Customer host: the metadata guard is written whole and starts before apt and cloudflared."
  }
  assert {
    condition = (
      linode_instance.gateway.type == "g6-standard-2" &&
      linode_instance.gateway.region == "ap-southeast" &&
      linode_instance.gateway.image == "linode/ubuntu26.04" &&
      linode_instance.gateway.backups_enabled == true &&
      linode_instance.gateway.tags == toset(["customer", "env:prod", "role:gw", "client:cacme0"]) &&
      linode_instance.gateway.root_pass == null &&
      length(linode_instance.gateway.authorized_keys) == 1
    )
    error_message = "Linode: size, region, image, backups, tag, gateway key only, no stored root password."
  }
  assert {
    condition     = linode_firewall.gateway.inbound_policy == "DROP" && linode_firewall.gateway.outbound_policy == "ACCEPT"
    error_message = "Firewall drops all inbound."
  }
}
run "maintenance_host_contract" {
  command = plan
  variables {
    hostname     = "prod-arc-maint-01"
    tags         = ["internal", "env:prod", "role:maint"]
    tailnet_tag  = "tag:maint-gateway"
    tunnel_token = null
  }
  assert {
    condition = (
      linode_instance.gateway.label == "prod-arc-maint-01" &&
      linode_instance.gateway.tags == toset(["internal", "env:prod", "role:maint"]) &&
      tailscale_tailnet_key.join[0].reusable == false &&
      tailscale_tailnet_key.join[0].preauthorized == true &&
      tailscale_tailnet_key.join[0].tags == toset(["tag:maint-gateway"]) &&
      !strcontains(base64decode(linode_instance.gateway.metadata[0].user_data), "path: /etc/cloudflared/token") &&
      !strcontains(base64decode(linode_instance.gateway.metadata[0].user_data), "arcforge-metadata-guard") &&
      strcontains(base64decode(linode_instance.gateway.metadata[0].user_data), "--advertise-tags=tag:maint-gateway") &&
      strcontains(base64decode(linode_instance.gateway.metadata[0].user_data), "PermitRootLogin no")
    )
    error_message = "The internal host must not acquire a customer identity."
  }
}
run "unsafe_hostname_is_refused" {
  command = plan
  variables { hostname = "host; touch /tmp/injected" }
  expect_failures = [var.hostname]
}
run "unsafe_tag_is_refused" {
  command = plan
  variables { tailnet_tag = "tag:maint;id" }
  expect_failures = [var.tailnet_tag]
}
run "host_without_any_way_in_is_refused" {
  command = plan
  variables { tunnel_token = null }
  expect_failures = [linode_instance.gateway]
}
