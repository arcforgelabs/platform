terraform {
  required_version = "1.13.1"

  required_providers {
    linode = {
      source  = "linode/linode"
      version = "4.7.0"
    }
    tailscale = {
      source  = "tailscale/tailscale"
      version = "0.29.2"
    }
  }

  # State in its own R2 bucket (tofu/bootstrap/README.md, Add a stack).
  backend "s3" {
    bucket = "arcforge-platform-tfstate-prod-forge-openbao"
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

  # The state holds the one-off tailnet join key, so the stack is class
  # `main`: never planned from a pull request. OpenTofu encrypts the state and
  # every saved plan with this stack's own passphrase,
  # secrets/tofu-state/prod-forge-openbao.sops.yaml; platform-tofu decrypts it
  # on the gateway and passes it as TF_VAR_state_passphrase.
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

provider "linode" {
  token = var.linode_token
}

# TAILSCALE_OAUTH_CLIENT_ID and TAILSCALE_OAUTH_CLIENT_SECRET come from
# platform-tofu: an OAuth client with scope auth_keys for tag:openbao.
provider "tailscale" {
  tailnet = "-"
}
