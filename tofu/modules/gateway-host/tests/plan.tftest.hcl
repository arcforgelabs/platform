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
  tailnet_tag            = "tag:customer"
  gateway_ssh_public_key = "ssh-ed25519 AAAATEST gateway"
}
run "customer_host_contract" {
  command = plan
  assert {
    condition = (
      tailscale_tailnet_key.join.reusable == false &&
      tailscale_tailnet_key.join.preauthorized == true &&
      tailscale_tailnet_key.join.tags == toset(["tag:customer"])
    )
    error_message = "Single-use, pre-approved tag:customer key."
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
    hostname    = "prod-arc-maint-01"
    tags        = ["internal", "env:prod", "role:maint"]
    tailnet_tag = "tag:maint-gateway"
  }
  assert {
    condition = (
      linode_instance.gateway.label == "prod-arc-maint-01" &&
      linode_instance.gateway.tags == toset(["internal", "env:prod", "role:maint"]) &&
      tailscale_tailnet_key.join.tags == toset(["tag:maint-gateway"]) &&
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
