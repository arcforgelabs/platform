terraform {
  required_version = "1.13.1"

  required_providers {
    linode = {
      source  = "linode/linode"
      version = "4.7.0"
    }
    vultr = {
      source  = "vultr/vultr"
      version = "2.33.2"
    }
  }

  # State in its own R2 bucket (tofu/bootstrap/README.md, Add a stack).
  backend "s3" {
    bucket = "arcforge-platform-tfstate-estate"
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

  # The state holds only what the clouds report (labels, addresses, sizes),
  # but every stack's state is encrypted the same way. Class `main`: the plan
  # keys can read the whole Linode account, so no pull request's code gets
  # them (README.md, Class).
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

# Both keys come as TF_VAR_ values from platform-tofu (plan/estate.env), so
# they pass its name allowlist. The Linode token may read Linodes only.
provider "linode" {
  token = var.linode_token
}

# Vultr has no read-only key. This one belongs to a main-account sub-user
# with servers access only, its API access limited to the gateway's
# addresses. This stack has no resource, so the code never writes with it.
provider "vultr" {
  api_key = var.vultr_api_key
}
