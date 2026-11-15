# ci-runner-1: Platform's own GitHub Actions runner box (thread "Cut GitHub
# Actions costs", Samuel 15 Nov 2026: "lets get the own private box now").
#
# Each job runs in a NEW container that is deleted after the job. The job is
# root inside its container and can run Docker there (Sysbox runtime, no
# privileged container), so the lanes that GitHub's throwaway machines run as
# root work here too, and no job can change the box for a later job.
#
# No inbound traffic and no shell: the Vultr firewall group has no rule, the
# host firewall drops all new inbound, SSH is masked and the box is not on the
# tailnet. The runners only call out to GitHub. To change the box, change
# this code and rebuild it: there is nothing on it to keep.
#
# Runners are just-in-time: for each job, ci-slot asks GitHub for a one-job
# runner config with the App key that only root on the host holds, and hands
# the config to the new container. A job never sees the App key, and its
# runner config is spent when the job ends.

# Change this to rebuild ci-runner-1 from scratch (a new image, a new App
# key, a new runner version): one apply replaces the server.
locals {
  build = "2026-11-15a"
}

resource "terraform_data" "build" {
  input = local.build
}

# No rule: Vultr drops all inbound traffic that no rule accepts.
resource "vultr_firewall_group" "ci" {
  description = "${var.label}: no inbound"
}

resource "vultr_instance" "ci" {
  label             = var.label
  hostname          = var.label
  region            = var.region
  plan              = var.plan
  os_id             = var.os_id
  firewall_group_id = vultr_firewall_group.ci.id
  tags              = ["prod", "ci-runner", "platform"]
  enable_ipv6       = false
  activation_email  = false
  ddos_protection   = false
  # Nothing to restore: a rebuild from code is the recovery.
  backups = "disabled"

  user_data = templatefile("${path.module}/cloud-init.yaml.tftpl", {
    hostname       = var.label
    app_id         = var.ci_runner_app_id
    app_key        = var.ci_runner_app_key
    sysbox_version = var.sysbox_version
    sysbox_sha256  = var.sysbox_sha256
    slots          = var.slots
    config = jsonencode({
      org          = var.github_org
      repository   = var.github_repository
      group        = var.runner_group
      labels       = ["self-hosted", "linux", "x64", var.runner_label]
      host         = var.label
      image        = "ci-runner-job:current"
      cpus         = var.slot_cpus
      memory       = var.slot_memory
      job_hours    = 6
      app_id       = var.ci_runner_app_id
      runner_build = var.runner_version
    })
    ci_slot    = file("${path.module}/files/ci-slot")
    dockerfile = file("${path.module}/files/Dockerfile")
    entrypoint = file("${path.module}/files/entrypoint.sh")
    image_args = "--build-arg BASE=${var.base_image} --build-arg RUNNER_VERSION=${var.runner_version} --build-arg RUNNER_SHA256=${var.runner_sha256}"
  })

  lifecycle {
    # The App key is in the user data, and a plan runs without it. A change
    # of the user data never replaces the box; only a new local.build does.
    ignore_changes       = [user_data]
    replace_triggered_by = [terraform_data.build]

    # Only apply/ci-runner.env holds the App id and key; a plan has
    # neither, by design. Both or neither, each in its form.
    precondition {
      condition = (var.ci_runner_app_id == "" && var.ci_runner_app_key == "") || (
        can(regex("^[0-9]{1,12}$", var.ci_runner_app_id)) &&
        can(regex("^[A-Za-z0-9+/=]+$", var.ci_runner_app_key)) &&
      length(var.ci_runner_app_key) >= 1200 && length(var.ci_runner_app_key) <= 6000)
      error_message = "Give ci_runner_app_id (the App's number) and ci_runner_app_key (base64 of its PEM key, one line) together, or neither."
    }
  }
}
