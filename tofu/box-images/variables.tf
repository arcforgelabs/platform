variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/box-images.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "stage" {
  type        = string
  description = <<-EOT
    What this commit asks for. Each change is its own reviewed pull request and Deploy record.
    off:  nothing.
    test: the builder, a wait for it to power off, the snapshot, the probe from the snapshot, and a wait for the probe to power off.
    keep: the snapshot only. The builder and the probe go.
  EOT
  default     = "off"

  validation {
    condition     = contains(["off", "test", "keep"], var.stage)
    error_message = "The stage is off, test or keep."
  }
}

variable "image" {
  type        = string
  description = "The image name: team-cloud, the OpenClaw version and a letter. A new name is a new snapshot. Keep it the same between test and keep."
  default     = "team-cloud-2026.11.10-a"

  validation {
    condition     = can(regex("^team-cloud-[0-9]{4}\\.[0-9]{1,2}\\.[0-9]{1,2}-[a-z]$", var.image))
    error_message = "Use team-cloud-<OpenClaw version>-<letter>, for example team-cloud-2026.11.10-a."
  }
}

variable "region" {
  type        = string
  description = "Vultr Sydney, the region of team cloud boxes (tofu/modules/team-cloud)."
  default     = "syd"
}

variable "os_id" {
  type        = number
  description = "Ubuntu 26.04 LTS x64, the same as tofu/modules/team-cloud."
  default     = 2760
}

# A snapshot starts on any plan whose disk is the same size or larger. The
# builder is small and cheap; the team cloud box is VX1 with a 120 GB disk.
variable "builder_plan" {
  type        = string
  description = "Vultr Regular Cloud Compute, 2 vCPU, 4 GB, 80 GB SSD, about US$0.03 an hour (Samuel, 24 Nov 2026: build the image on a cheaper box). It runs for less than 1 hour for each image."
  default     = "vc2-2c-4gb"

  validation {
    condition     = contains(["vc2-1c-2gb", "vc2-2c-4gb"], var.builder_plan)
    error_message = "Use vc2-1c-2gb or vc2-2c-4gb: a small plan whose disk (local.builder_disk_gb) is not larger than the team cloud box disk."
  }
}

variable "target_disk_gb" {
  type        = number
  description = "The smallest disk of a team cloud box: VX1 vx1-m-2c-16g-120s, 120 GB (tofu/modules/team-cloud). The builder disk must not be larger."
  default     = 120
}

variable "probe_plan" {
  type        = string
  description = "The probe is the real team cloud plan, so its start time is the time an order would see."
  default     = "vx1-m-2c-16g-120s"
}

variable "wait_builder" {
  type        = string
  description = "How long to wait for the builder to install, clean and power off. A slow builder stops the apply before the snapshot."
  default     = "25m"
}

variable "wait_probe" {
  type        = string
  description = "How long to wait for the probe's first boot to run its user data and power off."
  default     = "5m"
}
