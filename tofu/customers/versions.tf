terraform {
  required_version = "1.13.1"

  required_providers {
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "5.29.0"
    }
    linode = {
      source  = "linode/linode"
      version = "4.7.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "3.7.2"
    }
    tailscale = {
      source  = "tailscale/tailscale"
      version = "0.29.2"
    }
    vultr = {
      source  = "vultr/vultr"
      version = "2.33.2"
    }
  }

  # State in this stack's own R2 bucket. The bucket is not made yet: add
  # "customers" to state_stacks in tofu/bootstrap.
  backend "s3" {
    bucket = "arcforge-platform-tfstate-customers"
    key    = "terraform.tfstate"
    # The own state of a box: boxes/box-<box id>/terraform.tfstate, with its
    # own lock file (main.tf, One state for each box).
    workspace_key_prefix = "boxes"
    region               = "auto"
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

  # The state holds secrets (join keys, tunnel tokens, R2 tokens), so it and
  # every plan are encrypted. The passphrase will be
  # secrets/tofu-state/customers.sops.yaml; platform-tofu passes it as
  # TF_VAR_state_passphrase.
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

# CLOUDFLARE_API_TOKEN comes from platform-tofu (plan/ or apply/customers.env).
provider "cloudflare" {}

provider "linode" {
  token = var.linode_token
}

# Only a team server (modules/team-server) and a team cloud box
# (modules/team-cloud) use Vultr. The provider needs a
# value even when the plan holds no Vultr resource; the variable's default is
# a placeholder, and such a plan calls no Vultr API.
provider "vultr" {
  api_key = var.vultr_api_key
}

# The apply client needs auth_keys write with tag:customer.
provider "tailscale" {
  oauth_client_id     = regex("^tskey-client-([A-Za-z0-9]+)-", var.tailscale_oauth_client)[0]
  oauth_client_secret = var.tailscale_oauth_client
  tailnet             = "-"
}
