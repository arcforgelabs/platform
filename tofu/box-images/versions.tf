terraform {
  required_version = "1.13.1"

  required_providers {
    vultr = {
      source  = "vultr/vultr"
      version = "2.33.2"
    }
    # time_sleep waits for the builder to power itself off before the
    # snapshot, with no provisioner and no shell on the gateway.
    time = {
      source  = "hashicorp/time"
      version = "0.13.1"
    }
  }

  # State in its own R2 bucket (tofu/bootstrap/README.md, Add a stack).
  backend "s3" {
    bucket = "arcforge-platform-tfstate-box-images"
    key    = "terraform.tfstate"
    region = "auto"
    endpoints = {
      s3 = "https://fdc03af65091401927c0557d895df743.r2.cloudflarestorage.com"
    }
    use_path_style              = true
    skip_credentials_validation = true
    skip_region_validation      = true
    skip_requesting_account_id  = true
    skip_metadata_api_check     = true
    skip_s3_checksum            = true
    use_lockfile                = true
  }

  # The state holds no secret (the builder and the probe get none), but every
  # stack's state is encrypted the same way.
  encryption {
    key_provider "pbkdf2" "state" {
      passphrase = var.state_passphrase
    }

    method "aes_gcm" "state" {
      keys = key_provider.pbkdf2.state
    }

    state {
      method   = method.aes_gcm.state
      enforced = true
    }

    plan {
      method   = method.aes_gcm.state
      enforced = true
    }
  }
}

# VULTR_API_KEY comes from platform-tofu: svc-box-images-read in
# plan/box-images.env, svc-box-images in apply/box-images.env
# (tofu/vultr-identities). Both keys work only from the gateway's addresses.
provider "vultr" {}

provider "time" {}
