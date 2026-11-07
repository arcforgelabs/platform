terraform {
  required_version = "1.13.1"

  required_providers {
    random = {
      source  = "hashicorp/random"
      version = "3.7.2"
    }
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "5.27.0"
    }
    vultr = {
      source  = "vultr/vultr"
      version = "2.33.2"
    }
    tailscale = {
      source  = "tailscale/tailscale"
      version = "0.29.2"
    }
  }

  # State in its own R2 bucket (tofu/bootstrap/README.md, Add a stack).
  backend "s3" {
    bucket = "arcforge-platform-tfstate-work-gateway"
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

# VULTR_API_KEY comes from platform-tofu (apply/work-gateway.env). The
# key belongs to a Vultr sub-user that may manage servers only,
# with its API access limited to the gateway's addresses.
provider "vultr" {}

# TAILSCALE_OAUTH_CLIENT_ID and TAILSCALE_OAUTH_CLIENT_SECRET come from
# platform-tofu: an OAuth client with scope auth_keys for tag:openclaw-gateway.
provider "tailscale" {
  tailnet = "-"
}

# Scoped main-only token from platform-tofu, never a PR-readable key.
provider "cloudflare" {}
