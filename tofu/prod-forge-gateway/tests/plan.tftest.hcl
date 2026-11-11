# Plans the stack against fake providers: no credential, no network. Run
# from tofu/prod-forge-gateway:
#   tofu init -backend=false && tofu test
# It proves what the stack asks for, not that Linode or Tailscale accept it.

mock_provider "linode" {
  mock_resource "linode_firewall" {
    defaults = { id = "1000001" }
  }
}
mock_provider "tailscale" {
  mock_resource "tailscale_tailnet_key" {
    defaults = { key = "tskey-auth-synthetic-test" }
  }
}

variables {
  state_passphrase       = "test-passphrase-that-is-long-enough-000"
  linode_token           = "test"
  gateway_ssh_public_key = "ssh-ed25519 AAAATESTKEY old-gateway"
}

run "new_host" {
  command = plan

  assert {
    condition     = linode_instance.gateway.label == "prod-forge-gateway" && linode_instance.gateway.region == "ap-southeast"
    error_message = "Built beside the old host, in Sydney."
  }
  assert {
    condition     = linode_instance.gateway.image == "linode/ubuntu26.04"
    error_message = "Latest Ubuntu LTS."
  }
  assert {
    condition     = length(linode_instance.gateway.authorized_keys) == 1 && contains(linode_instance.gateway.authorized_keys, "ssh-ed25519 AAAATESTKEY old-gateway") && linode_instance.gateway.root_pass == null
    error_message = "Root gets the old gateway's deploy key only, and no stored password."
  }
  assert {
    condition     = linode_instance.gateway.backups_enabled == false
    error_message = "No Linode backups: they would copy every key out of our hands."
  }
  assert {
    condition     = linode_firewall.gateway.inbound_policy == "DROP" && linode_firewall.gateway.outbound_policy == "ACCEPT"
    error_message = "The Cloud Firewall drops all inbound traffic."
  }
  assert {
    condition     = tostring(linode_instance.gateway.firewall_id) == "1000001"
    error_message = "The firewall is attached at create time."
  }
  assert {
    condition     = tolist(tailscale_tailnet_key.join.tags) == tolist(["tag:gateway"]) && tailscale_tailnet_key.join.reusable == false && tailscale_tailnet_key.join.expiry == 3600
    error_message = "One single-use, one-hour join key, tag:gateway only."
  }
}

run "first_boot_has_one_ssh_door" {
  command = plan

  assert {
    condition = contains([
      for command in yamldecode(base64decode(linode_instance.gateway.metadata[0].user_data)).runcmd :
      jsonencode(command) == jsonencode(["bash", "/run/gateway-firstboot.sh"])
    ], true)
    error_message = "Delivered cloud-config must start the gateway setup script."
  }

  assert {
    condition     = contains(tailscale_tailnet_key.join.tags, "tag:gateway") && !strcontains(file("cloud-init.yaml.tftpl"), "--advertise-tags=tag:gateway --ssh") && strcontains(file("cloud-init.yaml.tftpl"), "iifname \"tailscale0\" tcp dport 2222 accept")
    error_message = "No Tailscale SSH; OpenSSH on the tailnet only."
  }
  assert {
    condition     = linode_instance.gateway.image == "linode/ubuntu26.04" && !strcontains(file("cloud-init.yaml.tftpl"), "docker")
    error_message = "No Docker on the gateway."
  }
}

run "only_gateway_names" {
  command = plan

  variables {
    label = "prod-something-else"
  }

  expect_failures = [var.label]
}

run "key_must_be_ed25519" {
  command = plan

  variables {
    gateway_ssh_public_key = "ssh-rsa AAAA old"
  }

  expect_failures = [var.gateway_ssh_public_key]
}

# The built host: the old gateway is gone, so its deploy key is no longer set.
run "key_may_be_empty_for_the_built_host" {
  command = plan

  variables {
    gateway_ssh_public_key = ""
  }

  assert {
    condition     = linode_instance.gateway.authorized_keys == null
    error_message = "No key: authorized_keys stays unset (ignored after build)."
  }
}
