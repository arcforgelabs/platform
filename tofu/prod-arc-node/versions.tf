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

  # State in this stack's own R2 bucket, from state_stacks in tofu/bootstrap
  # (tofu/bootstrap/README.md, Add a stack).
  backend "s3" {
    bucket = "arcforge-platform-tfstate-prod-arc-node"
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
    # A lock object beside the state. platform-tofu also takes a host lock,
    # because R2 support for the S3 conditional write is not yet proven.
    use_lockfile = true
  }

  # State and plan files are encrypted before they leave OpenTofu. The key
  # comes from this stack's own passphrase,
  # secrets/tofu-state/prod-arc-node.sops.yaml; platform-tofu decrypts it on
  # the gateway and passes it as TF_VAR_state_passphrase.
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

# TF_VAR_linode_token comes from platform-tofu: a read-only token for a plan,
# a read-write token for an apply. Both are minted on the gateway.
provider "linode" {
  token = var.linode_token
}

# TF_VAR_tailscale_oauth_client comes from platform-tofu. Its secret has the
# form tskey-client-<client id>-<secret part>, so the client id is read from
# it. The plan client has auth_keys read; the apply client has auth_keys
# write with tag:agent-node.
provider "tailscale" {
  oauth_client_id     = regex("^tskey-client-([A-Za-z0-9]+)-", var.tailscale_oauth_client)[0]
  oauth_client_secret = var.tailscale_oauth_client
  tailnet             = "-"
}
