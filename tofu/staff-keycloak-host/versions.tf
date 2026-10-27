terraform {
  required_version = "1.13.1"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "8.7.0"
    }
    tailscale = {
      source  = "tailscale/tailscale"
      version = "0.29.2"
    }
  }

  # State in its own R2 bucket (tofu/bootstrap/README.md, Add a stack).
  backend "s3" {
    bucket = "arcforge-platform-tfstate-staff-keycloak-host"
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

  # The state holds the one-off tailnet join key, so it is encrypted and the
  # stack is class `main`: never planned from a pull request.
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

# TF_VAR_google_access_token comes from platform-tofu: a one-hour token for
# this project's builder (apply) or viewer (plan) service account, minted on
# workstation-01 by identity@ (scripts/gcp/place-token). The gateway holds no
# standing Google key.
provider "google" {
  access_token = var.google_access_token
  project      = var.project
  region       = var.region
  zone         = var.zone
}

# TAILSCALE_OAUTH_CLIENT_ID and TAILSCALE_OAUTH_CLIENT_SECRET come from
# platform-tofu: an OAuth client with scope auth_keys for tag:staff-keycloak.
provider "tailscale" {
  tailnet = "-"
}
