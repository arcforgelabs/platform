# Plans the stack against fake providers: no credential, no network. Run
# from tofu/prod-forge-openbao:
#   tofu init -backend=false && tofu test
# It proves what the stack asks for, not that Linode or Tailscale accept it.

mock_provider "linode" {
  mock_resource "linode_firewall" {
    defaults = { id = "1000002" }
  }
  mock_resource "linode_instance" {
    defaults = { id = "1000003" }
  }
  mock_resource "linode_placement_group" {
    defaults = { id = "1000004" }
  }
}
mock_provider "tailscale" {}

# Each voter on its own Linode host, as the live plan must find them. The
# mock gives every instance the same host_uuid otherwise.
override_resource {
  target = linode_instance.openbao
  values = { id = "1000003", host_uuid = "host-a" }
}
override_resource {
  target = linode_instance.raft_node["prod-forge-openbao-2"]
  values = { id = "1000005", host_uuid = "host-b" }
}
override_resource {
  target = linode_instance.raft_node["prod-forge-openbao-3"]
  values = { id = "1000006", host_uuid = "host-c" }
}
override_resource {
  target = linode_instance.raft_node["prod-forge-openbao-4"]
  values = { id = "1000007", host_uuid = "host-d" }
}
override_resource {
  target = linode_instance.raft_node["prod-forge-openbao-5"]
  values = { id = "1000008", host_uuid = "host-e" }
}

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
    condition     = tolist(tailscale_tailnet_key.join.tags) == tolist(["tag:openbao-drill"])
    error_message = "The drill never gets a production-voter tag or access to its cluster ports."
  }
  assert {
    condition     = length(linode_instance.unseal) == 0 && length(tailscale_tailnet_key.unseal) == 0 && length(linode_instance.raft_node) == 0 && length(tailscale_tailnet_key.raft_node) == 0 && length(linode_firewall.raft_node) == 0
    error_message = "The drill workspace never makes an unseal box."
  }
  assert {
    condition     = length(linode_placement_group.voters) == 0 && length(linode_placement_group_assignment.voter) == 0
    error_message = "The drill host joins no placement group: the group is for the live voters only."
  }
}

run "voter_spread" {
  command = plan

  assert {
    condition     = linode_placement_group.voters[0].placement_group_type == "anti_affinity:local" && linode_placement_group.voters[0].placement_group_policy == "strict" && linode_placement_group.voters[0].region == "ap-southeast"
    error_message = "One strict anti-affinity group in Sydney: no host carries two voters."
  }
  assert {
    condition     = toset(keys(linode_placement_group_assignment.voter)) == toset(["prod-forge-openbao", "prod-forge-openbao-2", "prod-forge-openbao-3", "prod-forge-openbao-4", "prod-forge-openbao-5"])
    error_message = "All five voters join the group, and nothing else (Sydney allows five in a strict group)."
  }
  assert {
    condition     = linode_instance.openbao.placement_group_externally_managed == true && alltrue([for v in linode_instance.raft_node : v.placement_group_externally_managed == true])
    error_message = "The assignment resources own membership, so a group change never replaces a voter."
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

run "additional_voters" {
  command = plan
  assert {
    condition     = toset(keys(linode_instance.raft_node)) == toset(["prod-forge-openbao-2", "prod-forge-openbao-3", "prod-forge-openbao-4", "prod-forge-openbao-5"])
    error_message = "Exactly two additional voters; do not rename the existing main host."
  }
  assert {
    condition = alltrue([for k, v in linode_instance.raft_node :
      v.type == "g6-standard-1" && v.region == "ap-southeast" && v.image == "linode/ubuntu26.04" &&
      v.swap_size == 0 && !v.backups_enabled && tostring(v.firewall_id) == "1000002" &&
      tolist(v.authorized_keys) == tolist(["ssh-ed25519 AAAATESTKEY gateway"])
    ])
    error_message = "Voters use the main host's shape and only the gateway deploy key behind a create-time firewall."
  }
  assert {
    condition = alltrue([for v in linode_firewall.raft_node :
      v.inbound_policy == "DROP" && v.outbound_policy == "ACCEPT" && length(v.inbound) == 0
    ])
    error_message = "No internet ingress, including API, Raft and SSH."
  }
  assert {
    condition = alltrue([for v in tailscale_tailnet_key.raft_node :
      !v.reusable && !v.ephemeral && v.preauthorized && v.expiry == 3600 &&
      tolist(v.tags) == tolist(["tag:openbao"]) && v.recreate_if_invalid == "never"
    ])
    error_message = "Each voter gets its own single-use, pre-approved tag:openbao key."
  }
}

run "voter_spread_shared_host_stops_plan" {
  command = plan

  # prod-forge-openbao-2 on host-a, the same host as prod-forge-openbao.
  override_resource {
    target = linode_instance.raft_node["prod-forge-openbao-2"]
    values = { id = "1000005", host_uuid = "host-a" }
  }

  # The host check fails the plan before any write.
  expect_failures = [linode_placement_group.voters]
}

run "voter_spread_missing_host_stops_plan" {
  command = plan

  # prod-forge-openbao-3 reports no host: the check cannot run, so it fails.
  override_resource {
    target = linode_instance.raft_node["prod-forge-openbao-3"]
    values = { id = "1000006", host_uuid = "" }
  }

  expect_failures = [linode_placement_group.voters]
}
