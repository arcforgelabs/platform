# Plans the stack against fake providers: no credential, no network. Run
# from tofu/prod-forge-openbao:
#   tofu init -backend=false && tofu test
# It proves what the stack asks for, not that Linode or Tailscale accept it.

mock_provider "linode" {
  mock_resource "linode_firewall" {
    defaults = { id = "1000002" }
  }
}
mock_provider "tailscale" {}

variables {
  state_passphrase       = "test-passphrase-that-is-long-enough-000"
  linode_token           = "test"
  gateway_ssh_public_key = "ssh-ed25519 AAAATESTKEY gateway"
}

run "host" {
  command = plan

  assert {
    condition     = linode_instance.openbao.label == "prod-forge-openbao" && linode_instance.openbao.region == "ap-southeast"
    error_message = "prod-forge-openbao, in Sydney."
  }
  assert {
    condition     = linode_instance.openbao.image == "linode/ubuntu26.04"
    error_message = "Latest Ubuntu LTS."
  }
  assert {
    condition     = linode_instance.openbao.swap_size == 0 && linode_instance.openbao.backups_enabled == false
    error_message = "No swap (secrets never page to disk) and no Linode backups (Raft snapshots go to R2)."
  }
  assert {
    condition     = linode_firewall.openbao.inbound_policy == "DROP" && linode_firewall.openbao.outbound_policy == "ACCEPT"
    error_message = "The Cloud Firewall drops all inbound traffic."
  }
  assert {
    condition     = tostring(linode_instance.openbao.firewall_id) == "1000002"
    error_message = "The firewall is attached at create time."
  }
  assert {
    # The Linode API refuses an image with no authorized_keys, authorized_users
    # or root_pass (first apply, 27 Oct 2026, Deploy #395).
    condition     = tolist(linode_instance.openbao.authorized_keys) == tolist(["ssh-ed25519 AAAATESTKEY gateway"])
    error_message = "Root's only key is the gateway's deploy key, the one cloud-init lets in."
  }
  assert {
    condition     = tolist(tailscale_tailnet_key.join.tags) == tolist(["tag:openbao"]) && tailscale_tailnet_key.join.reusable == false && tailscale_tailnet_key.join.expiry == 3600
    error_message = "One single-use, one-hour join key, tag:openbao only."
  }
}

run "one_ssh_door" {
  command = plan

  assert {
    condition     = contains(tailscale_tailnet_key.join.tags, "tag:openbao") && strcontains(file("cloud-init.yaml.tftpl"), "--advertise-tags=$${tag}\n") && !strcontains(file("cloud-init.yaml.tftpl"), "--advertise-tags=$${tag} --ssh")
    error_message = "No Tailscale SSH (security#11); OpenSSH on the tailnet only."
  }
}

run "drill_label" {
  command = plan

  variables {
    label = "prod-forge-openbao-drill"
  }

  assert {
    condition     = linode_instance.openbao.label == "prod-forge-openbao-drill"
    error_message = "The restore drill builds its own host."
  }
  assert {
    condition = (
      toset(tailscale_tailnet_key.join.tags) == toset(["tag:openbao-drill"]) &&
      strcontains(base64decode(linode_instance.openbao.metadata[0].user_data), "--advertise-tags=tag:openbao-drill")
    )
    error_message = "The drill join key and first boot must use only the separate drill tag."
  }
  assert {
    condition     = length(linode_instance.unseal) == 0 && length(tailscale_tailnet_key.unseal) == 0
    error_message = "The drill workspace never makes an unseal box."
  }
}

run "unseal_box" {
  command = plan

  assert {
    condition     = linode_instance.unseal["prod-forge-openbao-unseal"].type == "g6-nanode-1" && linode_instance.unseal["prod-forge-openbao-unseal"].region == "ap-southeast" && linode_instance.unseal["prod-forge-openbao-unseal"].image == "linode/ubuntu26.04"
    error_message = "One Nanode in Sydney, latest Ubuntu LTS."
  }
  assert {
    condition     = linode_instance.unseal["prod-forge-openbao-unseal"].swap_size == 0 && linode_instance.unseal["prod-forge-openbao-unseal"].backups_enabled == false
    error_message = "No swap and no Linode backups, like the main host."
  }
  assert {
    condition     = linode_firewall.unseal["prod-forge-openbao-unseal"].inbound_policy == "DROP" && linode_firewall.unseal["prod-forge-openbao-unseal"].label == "prod-forge-openbao-unseal-fw"
    error_message = "Its own firewall, dropping all inbound."
  }
  assert {
    condition     = tolist(tailscale_tailnet_key.unseal["prod-forge-openbao-unseal"].tags) == tolist(["tag:openbao-unseal"]) && tailscale_tailnet_key.unseal["prod-forge-openbao-unseal"].reusable == false && tailscale_tailnet_key.unseal["prod-forge-openbao-unseal"].expiry == 3600
    error_message = "One single-use, one-hour join key, tag:openbao-unseal only."
  }
  assert {
    condition     = tolist(linode_instance.unseal["prod-forge-openbao-unseal"].authorized_keys) == tolist(["ssh-ed25519 AAAATESTKEY gateway"])
    error_message = "Root's only key is the gateway's deploy key."
  }
}

run "unseal_box_off" {
  command = plan

  variables {
    unseal_box = false
  }

  assert {
    condition     = length(linode_instance.unseal) == 0
    error_message = "unseal_box = false makes no unseal box."
  }
}

run "wrong_label_refused" {
  command = plan

  variables {
    label = "prod-forge-openbao-2"
  }

  expect_failures = [var.label]
}
