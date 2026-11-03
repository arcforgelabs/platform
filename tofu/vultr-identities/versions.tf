terraform {
  required_version = "1.13.1"

  required_providers {
    random = {
      source  = "hashicorp/random"
      version = "3.7.2"
    }
    vultr = {
      source  = "vultr/vultr"
      version = "2.33.2"
    }
  }

  # State in its own R2 bucket (tofu/bootstrap/README.md, Add a stack).
  backend "s3" {
    bucket = "arcforge-platform-tfstate-vultr-identities"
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

  # The state holds every identity's API key and password, so it is
  # encrypted, and the stack is never planned from the runner (README.md).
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

# VULTR_API_KEY comes from platform-tofu (apply/vultr-identities.env). Only
# a key that may manage users can make users, and such a key can make itself
# an owner. So no such key is kept: Samuel turns on his owner API key for one
# apply, limited to the gateway's addresses, and deletes it straight after
# (README.md, Apply). Between applies this stack has no key at all.
provider "vultr" {}
