# Baked images for team cloud boxes (docs/plans/box-images.md).
#
# The builder is a stock Ubuntu box with no secret: no SSH key, no tunnel,
# no tailnet, and a firewall group with no inbound rule. Its user data
# installs the software that is the same on every box, cleans the disk and
# powers the box off. Only then is the snapshot taken, so the image cannot
# hold a secret: the box never had one.
#
# The probe is a box from the snapshot on the real team cloud plan. Its own
# user data writes a marker and powers it off, which proves that a box from
# the image runs its own first-boot user data (the tunnel token of a real
# box comes the same way). OpenTofu prints the creation time of the builder
# (a stock start) and of the probe (a snapshot start).
locals {
  # The pins come from the openclaw-gateway role, so the image and the role
  # can never name different versions. The role still runs every task on a
  # box from the image: an old image is slower, never wrong.
  role = yamldecode(file("${path.module}/../../ansible/roles/openclaw-gateway/defaults/main.yml"))

  # Vultr /v2/plans, Sydney, 24 November 2026.
  builder_disk_gb = {
    "vc2-1c-2gb" = 55
    "vc2-2c-4gb" = 80
  }

  build = var.stage == "test"
  keep  = var.stage != "off"

  builder_label = "box-image-builder-${var.image}"
  probe_label   = "box-image-probe-${var.image}"
  tags          = ["box-image", "env:prod", "image:${var.image}"]
}

# No rule: Vultr drops all inbound traffic before the builder or the probe
# sees it. Neither box has a way in, and neither needs one.
resource "vultr_firewall_group" "image" {
  count       = local.build ? 1 : 0
  description = "box-images ${var.image}: no inbound rule (tofu/box-images)"
}

resource "vultr_instance" "builder" {
  count             = local.build ? 1 : 0
  label             = local.builder_label
  hostname          = "box-image-builder"
  region            = var.region
  plan              = var.builder_plan
  os_id             = var.os_id
  firewall_group_id = vultr_firewall_group.image[0].id
  tags              = local.tags
  enable_ipv6       = false
  backups           = "disabled"
  activation_email  = false

  user_data = templatefile("${path.module}/builder.yaml.tftpl", {
    image                 = var.image
    openclaw_version      = local.role.openclaw_gateway_version
    node_major            = local.role.openclaw_gateway_node_major
    nodesource_key_url    = local.role.openclaw_gateway_nodesource_key_url
    nodesource_key_fpr    = local.role.openclaw_gateway_nodesource_key_fpr
    gh_key_url            = local.role.openclaw_gateway_gh_key_url
    gh_key_fprs           = join(" ", sort(local.role.openclaw_gateway_gh_key_fprs))
    installer_url         = local.role.openclaw_gateway_installer_url
    cache_dir             = local.role.openclaw_gateway_cache_dir
    service_user          = local.role.openclaw_gateway_user
    service_home          = local.role.openclaw_gateway_home
    brew_prefix           = local.role.openclaw_gateway_brew_prefix
    brew_installer_commit = local.role.openclaw_gateway_brew_installer_commit
    brew_installer_sha256 = local.role.openclaw_gateway_brew_installer_sha256
  })

  lifecycle {
    precondition {
      condition     = local.builder_disk_gb[var.builder_plan] <= var.target_disk_gb
      error_message = "The builder disk is larger than the team cloud box disk: a box could not start from the image."
    }
  }
}

resource "time_sleep" "builder" {
  count           = local.build ? 1 : 0
  create_duration = var.wait_builder
  triggers        = { id = vultr_instance.builder[0].id }
}

# Read after the wait. The builder powers off only when every install step
# passed and the disk is clean (builder.yaml.tftpl, set -e). If it still runs,
# the apply stops here and no snapshot is taken.
data "vultr_instance" "builder_done" {
  count = local.build ? 1 : 0

  filter {
    name   = "label"
    values = [local.builder_label]
  }

  depends_on = [time_sleep.builder]

  lifecycle {
    postcondition {
      condition     = self.power_status == "stopped"
      error_message = "The builder has not powered itself off: an install step failed or took too long. No snapshot is taken. Read its console in the Vultr dashboard."
    }
  }
}

# Holds the builder's ID, so the snapshot stays when stage keep removes the
# builder.
resource "terraform_data" "builder_id" {
  count = local.keep ? 1 : 0
  input = try(data.vultr_instance.builder_done[0].id, "removed")

  lifecycle {
    ignore_changes = [input]
  }
}

resource "vultr_snapshot" "image" {
  count       = local.keep ? 1 : 0
  instance_id = terraform_data.builder_id[0].output
  description = var.image

  lifecycle {
    ignore_changes = [instance_id]
  }
}

resource "vultr_instance" "probe" {
  count             = local.build ? 1 : 0
  label             = local.probe_label
  hostname          = "box-image-probe"
  region            = var.region
  plan              = var.probe_plan
  snapshot_id       = vultr_snapshot.image[0].id
  firewall_group_id = vultr_firewall_group.image[0].id
  tags              = local.tags
  enable_ipv6       = false
  backups           = "disabled"
  activation_email  = false

  # The probe's own first-boot user data: the role of a real box's tunnel
  # token. If cloud-init thinks the box is old, this never runs and the probe
  # stays on.
  user_data = templatefile("${path.module}/probe.yaml.tftpl", {})
}

resource "time_sleep" "probe" {
  count           = local.build ? 1 : 0
  create_duration = var.wait_probe
  triggers        = { id = vultr_instance.probe[0].id }
}

data "vultr_instance" "probe_done" {
  count = local.build ? 1 : 0

  filter {
    name   = "label"
    values = [local.probe_label]
  }

  depends_on = [time_sleep.probe]

  lifecycle {
    postcondition {
      condition     = self.power_status == "stopped"
      error_message = "The probe did not run its own user data: cloud-init on a box from the image does not see a new instance. Do not use this image."
    }
  }
}

# A warning, not a stop: the image name should carry the OpenClaw version it
# installs, so versions.yaml names an image that matches the role's pin.
check "image_names_the_pin" {
  assert {
    condition     = var.stage != "test" || strcontains(var.image, local.role.openclaw_gateway_version)
    error_message = "The image name does not carry the role's OpenClaw version (${local.role.openclaw_gateway_version}). Rename it before the test."
  }
}
