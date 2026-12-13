# Plans the stack against fake providers: no credential, no network. Run
# from tofu/box-images:
#   tofu init -backend=false && tofu test
# It proves what the stack asks for, not that Vultr accepts it.

mock_provider "vultr" {
  mock_resource "vultr_instance" {
    defaults = { id = "11111111-2222-3333-4444-555555555555", date_created = "2026-11-24T00:00:00+00:00" }
  }
  mock_resource "vultr_snapshot" {
    defaults = { id = "66666666-7777-8888-9999-000000000000", size = 6000000000 }
  }
  mock_data "vultr_instance" {
    defaults = { id = "11111111-2222-3333-4444-555555555555", power_status = "stopped" }
  }
}

mock_provider "time" {}

variables {
  image            = "team-cloud-${yamldecode(file("../../ansible/roles/openclaw-gateway/defaults/main.yml")).openclaw_gateway_version}-a"
  state_passphrase = "synthetic-state-passphrase-32-characters"
}

run "off_plans_nothing" {
  command = plan

  assert {
    condition     = length(vultr_instance.builder) == 0 && length(vultr_snapshot.image) == 0 && length(vultr_instance.probe) == 0
    error_message = "Stage off must plan no box and no snapshot."
  }
}

run "test_builder_has_no_way_in_and_no_secret" {
  command = plan

  variables {
    stage = "test"
  }

  assert {
    condition     = vultr_instance.builder[0].plan == "vc2-2c-4gb" && vultr_instance.builder[0].ssh_key_ids == null
    error_message = "The builder is the small plan and gets no SSH key."
  }

  assert {
    condition     = !can(regex("(authorized_keys|ssh-ed25519 |ssh-rsa |tskey-|eyJ[A-Za-z0-9_-]{8}|BEGIN [A-Z ]*PRIVATE|cloudflared|tunnel run)", vultr_instance.builder[0].user_data))
    error_message = "The builder's user data must hold no secret and no key."
  }

  assert {
    condition     = strcontains(vultr_instance.builder[0].user_data, "cloud-init clean --logs --seed --machine-id") && strcontains(vultr_instance.builder[0].user_data, "rm -f /etc/ssh/ssh_host_*") && endswith(trimspace(split("runcmd:", vultr_instance.builder[0].user_data)[0]), "poweroff")
    error_message = "The builder must clean cloud-init, the host keys and the machine ID, then power off as its last step."
  }

  assert {
    condition     = can(regex("--version [0-9]{4}\\.[0-9]+\\.[0-9]+ --verify", vultr_instance.builder[0].user_data)) && can(regex("node_[0-9]+\\.x", vultr_instance.builder[0].user_data))
    error_message = "The builder must install the role's pinned OpenClaw and Node versions."
  }

  assert {
    condition     = vultr_firewall_group.image[0].description == "box-images ${var.image}: no inbound rule (tofu/box-images)"
    error_message = "The builder's firewall group has no inbound rule."
  }

  assert {
    condition     = vultr_instance.probe[0].plan == "vx1-g-2c-8g-120s" && vultr_instance.probe[0].snapshot_id == "66666666-7777-8888-9999-000000000000"
    error_message = "The probe starts from the snapshot on the real team cloud plan."
  }
}

run "test_snapshot_waits_for_power_off" {
  command = apply

  variables {
    stage = "test"
  }

  assert {
    condition     = vultr_snapshot.image[0].instance_id == "11111111-2222-3333-4444-555555555555" && output.image.snapshot_id == "66666666-7777-8888-9999-000000000000"
    error_message = "The snapshot is taken from the builder after it powered off."
  }
}

run "keep_removes_builder_and_probe" {
  command = plan

  variables {
    stage = "keep"
  }

  assert {
    condition     = length(vultr_instance.builder) == 0 && length(vultr_instance.probe) == 0 && length(vultr_snapshot.image) == 1
    error_message = "Stage keep keeps the snapshot only."
  }

  assert {
    condition     = vultr_snapshot.image[0].instance_id == "11111111-2222-3333-4444-555555555555"
    error_message = "Removing the builder must not replace the snapshot."
  }
}

run "builder_still_on_stops_the_snapshot" {
  command = apply

  variables {
    stage = "test"
    image = "team-cloud-${yamldecode(file("../../ansible/roles/openclaw-gateway/defaults/main.yml")).openclaw_gateway_version}-b"
  }

  override_data {
    target = data.vultr_instance.builder_done[0]
    values = { id = "11111111-2222-3333-4444-555555555555", power_status = "running" }
  }

  expect_failures = [data.vultr_instance.builder_done[0]]
}

run "image_version_mismatch_is_reported" {
  command = plan

  variables {
    stage = "test"
    image = "team-cloud-2026.11.10-a"
  }

  expect_failures = [check.image_names_the_pin]
}

run "large_builder_is_refused" {
  command = plan

  variables {
    stage          = "test"
    builder_plan   = "vc2-2c-4gb"
    target_disk_gb = 60
  }

  expect_failures = [vultr_instance.builder[0]]
}
