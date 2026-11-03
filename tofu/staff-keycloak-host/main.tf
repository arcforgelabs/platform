# prod-staff-keycloak: the staff Keycloak, alone on its own Google Cloud
# project (platform#182). It guards every Linode, so it is not in the Linode
# account. It moved from Vultr on 27 Oct 2026, when Vultr closed the identity
# account (#385). Tailnet only: its own network has no ingress rule, so Google
# drops every inbound packet from the internet, and the host joins the tailnet
# at first boot. Tailscale SSH is off (security#11). The host configures
# itself at first boot; the realm is OpenTofu code in tofu/staff-keycloak.

# Change build to rebuild prod-staff-keycloak: one apply replaces the join
# key and the instance. First delete the old prod-staff-keycloak device in
# the Tailscale console, or first boot stops on the tailnet name check for
# prod-staff-keycloak.tail652898.ts.net.
locals {
  build = "2026-10-29a"
}

# A one-off key to join the tailnet, tagged tag:staff-keycloak. Single use,
# pre-approved, one hour. It is in the encrypted state and in the instance's
# user data; after first boot it is spent.
resource "tailscale_tailnet_key" "join" {
  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = ["tag:staff-keycloak"]
  description         = "${var.label} first boot ${local.build}"
  recreate_if_invalid = "never"
}

# Its own network, not "default" (which allows SSH, RDP and ICMP from the
# internet). No firewall rule: Google's implied rules deny all ingress and
# allow egress. Tailscale needs no inbound port; it connects out and
# traverses NAT.
resource "google_compute_network" "keycloak" {
  name                    = var.label
  description             = "${var.label}: no ingress"
  auto_create_subnetworks = false
}

resource "google_compute_subnetwork" "keycloak" {
  name                     = var.label
  network                  = google_compute_network.keycloak.id
  region                   = var.region
  ip_cidr_range            = "10.80.0.0/28"
  private_ip_google_access = false
}

# Daily disk snapshots in Sydney, kept 14 days. They hold the nightly
# pg_dump as well. The registered YubiKeys are only in this database.
resource "google_compute_resource_policy" "daily" {
  name   = "${var.label}-daily"
  region = var.region

  snapshot_schedule_policy {
    schedule {
      daily_schedule {
        days_in_cycle = 1
        start_time    = "17:00" # 03:30 Adelaide time (UTC)
      }
    }
    retention_policy {
      max_retention_days    = 14
      on_source_disk_delete = "KEEP_AUTO_SNAPSHOTS"
    }
    snapshot_properties {
      storage_locations = [var.region]
    }
  }
}

resource "google_compute_instance" "keycloak" {
  name         = var.label
  hostname     = "${var.label}.internal"
  machine_type = var.machine_type
  zone         = var.zone
  tags         = ["staff-keycloak"]
  labels       = { env = "prod", role = "staff-keycloak", owner = "platform" }

  boot_disk {
    initialize_params {
      image = var.image
      size  = 20
      type  = "pd-balanced"
    }
  }

  # An ephemeral public address for outbound traffic only (Tailscale, apt,
  # the Keycloak image). The network has no ingress rule. No IPv6.
  network_interface {
    subnetwork = google_compute_subnetwork.keycloak.id
    access_config {}
  }

  shielded_instance_config {
    enable_secure_boot          = true
    enable_vtpm                 = true
    enable_integrity_monitoring = true
  }

  # No service account: nothing on the host can call Google APIs.

  metadata = merge({
    # Only the gateway's key, for the build window, in user-data below.
    # Project-wide SSH keys and OS Login stay off; sshd allows root only.
    block-project-ssh-keys = "TRUE"
    enable-oslogin         = "FALSE"
    serial-port-enable     = "FALSE"

    # The door (door.tf): installed at every boot by Google's guest agent.
    startup-script = file("${path.module}/door-startup.sh")

    # First boot (cloud-init reads user-data from the metadata server).
    user-data = templatefile("${path.module}/cloud-init.yaml.tftpl", {
      hostname               = var.label
      fqdn                   = "${var.label}.${var.tailnet_domain}"
      tailscale_version      = var.tailscale_version
      tailscale_apt_key_fpr  = "2596A99EAAB33821893C0A79458CA832957F5868" # gitleaks:allow (public key fingerprint)
      authkey                = tailscale_tailnet_key.join.key
      keycloak_image         = var.keycloak_image
      keycloak_theme_url     = "https://github.com/arcforgelabs/console/releases/download/${var.keycloak_theme_release}/arcforge-keycloak-theme-${var.keycloak_theme_release}.jar"
      keycloak_theme_sha256  = var.keycloak_theme_sha256
      gateway_ssh_public_key = var.gateway_ssh_public_key
      # UTC, as OpenSSH expiry-time reads it. Fixed at create (user-data is ignored after).
      gateway_ssh_expiry = formatdate("YYYYMMDDhhmm", timeadd(plantimestamp(), "${var.gateway_ssh_window_hours}h"))
      yubico_roots       = trimspace(file("${path.module}/yubico-fido-roots.pem"))
    })
  }, local.door_key == "" ? {} : { door-key = local.door_key })

  lifecycle {
    # The join key is spent after first boot. Changed user data alone never
    # replaces the host and its database. Only a new key (local.build) does.
    ignore_changes       = [metadata["user-data"]]
    replace_triggered_by = [tailscale_tailnet_key.join]
    # The host holds the staff realm and its passkeys (rebuilt 2 Nov 2026,
    # platform#385). To rebuild again, set this to false in a pull request.
    prevent_destroy = true

    # The door stays open at most 6 hours (door.tf).
    precondition {
      condition     = var.door_until == "" || timecmp(var.door_until, timeadd(plantimestamp(), "6h")) <= 0
      error_message = "door_until is more than 6 hours after this plan. Pick a closer time."
    }
  }
}

resource "google_compute_disk_resource_policy_attachment" "daily" {
  name = google_compute_resource_policy.daily.name
  disk = google_compute_instance.keycloak.name
  zone = var.zone
}
