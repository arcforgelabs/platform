# Restore drill (platform#599, step 1): prove the staff database comes back
# from a disk snapshot, with no door into the live host. Operators run only
# plain `platform-tofu apply`, so the switch is code: a pull request sets
# restore_drill's default.
#
#   restore_drill = true, then `platform-tofu apply tofu/staff-keycloak-host`:
#     a fresh snapshot of the live disk, a disk from it and a scratch machine
#     with no public address (the network has no NAT, so it reaches nothing).
#     First boot of the copy runs only drill-check.sh, which prints counts
#     (no secret, no name) between DRILL-BEGIN and DRILL-END on serial port 1.
#   about five minutes later, `platform-tofu apply` again (no changes): its
#     Outputs show restore_drill_report.
#   clean-up the same hour: `platform-tofu destroy-target` for
#     google_compute_instance.drill[0], google_compute_disk.drill[0] and
#     google_compute_snapshot.drill[0], then a pull request sets the default
#     back to false.
#
# The copy holds the realm's private signing keys, so it lives only in this
# project, has no service account and no public address, and is removed the
# same hour.

variable "restore_drill" {
  type        = bool
  description = "true makes the restore drill snapshot, disk and scratch machine; false removes them."
  # Deploy #603: on for the drill only. Set back to false right after it.
  default = true
}

locals {
  drill = var.restore_drill ? 1 : 0
}

resource "google_compute_snapshot" "drill" {
  count       = local.drill
  name        = "${var.label}-drill"
  source_disk = google_compute_instance.keycloak.boot_disk[0].source
  zone        = var.zone
  # A crash-consistent copy of the running disk: PostgreSQL replays its
  # write-ahead log at start, as after a power cut.
  storage_locations = [var.region]
}

resource "google_compute_disk" "drill" {
  count    = local.drill
  name     = "${var.label}-drill"
  zone     = var.zone
  type     = "pd-balanced"
  snapshot = google_compute_snapshot.drill[0].id
}

resource "google_compute_instance" "drill" {
  count        = local.drill
  name         = "${var.label}-drill"
  machine_type = var.machine_type
  zone         = var.zone
  labels       = { env = "drill", role = "staff-keycloak", owner = "platform" }

  boot_disk {
    source      = google_compute_disk.drill[0].id
    auto_delete = false
  }

  # No access_config: no public address. The network has no router or NAT,
  # so the copy cannot reach the tailnet, Linode, OpenBao or the internet.
  network_interface {
    subnetwork = google_compute_subnetwork.keycloak.id
  }

  shielded_instance_config {
    enable_secure_boot          = true
    enable_vtpm                 = true
    enable_integrity_monitoring = true
  }

  metadata = {
    block-project-ssh-keys = "TRUE"
    enable-oslogin         = "FALSE"
    serial-port-enable     = "FALSE"
    # A new instance, so cloud-init runs this user-data once; the live host's
    # first-boot script does not run again.
    user-data = templatefile("${path.module}/drill-cloud-init.yaml.tftpl", {
      check = file("${path.module}/drill-check.sh")
    })
  }
}

# Serial port 1 of the scratch machine, read by -refresh-only after boot.
data "google_compute_instance_serial_port" "drill" {
  count    = local.drill
  instance = google_compute_instance.drill[0].name
  zone     = var.zone
  port     = 1
}

output "restore_drill_report" {
  description = "Counts from the restored copy, or a note that the drill is off or not finished."
  value = (
    var.restore_drill
    ? try(regex("DRILL-BEGIN\\s*([\\s\\S]*?)\\s*DRILL-END", data.google_compute_instance_serial_port.drill[0].contents)[0], "not finished: wait, then apply -refresh-only")
    : "drill off"
  )
}
