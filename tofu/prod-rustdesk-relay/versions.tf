terraform {
  required_version = "1.13.1"

  required_providers {
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "5.27.0"
    }
    linode = {
      source  = "linode/linode"
      version = "4.7.0"
    }
    tailscale = {
      source  = "tailscale/tailscale"
      version = "0.29.2"
    }
  }

  # State in this stack's own R2 bucket. The bucket is made by adding
  # "prod-rustdesk-relay" to state_stacks in tofu/bootstrap.
  backend "s3" {
    bucket = "arcforge-platform-tfstate-prod-rustdesk-relay"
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

  # The state holds the tailnet join key, so it and every plan are encrypted.
  # platform-tofu passes the passphrase as TF_VAR_state_passphrase.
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

# CLOUDFLARE_API_TOKEN comes from platform-tofu (plan/ or apply/prod-rustdesk-relay.env).
provider "cloudflare" {}

provider "linode" {
  token = var.linode_token
}

# The apply client needs auth_keys write with tag:rustdesk-relay.
provider "tailscale" {
  oauth_client_id     = regex("^tskey-client-([A-Za-z0-9]+)-", var.tailscale_oauth_client)[0]
  oauth_client_secret = var.tailscale_oauth_client
  tailnet             = "-"
}
