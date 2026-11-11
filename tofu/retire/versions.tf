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
  }

  # State in its own R2 bucket (tofu/bootstrap/README.md, Add a stack).
  backend "s3" {
    bucket = "arcforge-platform-tfstate-retire"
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

  # The state holds the deleted items' settings only, but every stack's state
  # is encrypted the same way.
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

# LINODE_TOKEN is not on platform-tofu's allowlist, so the token comes as
# TF_VAR_linode_retire_token from apply/retire.env: a short-lived child of
# the Linode parent (linode-mint-token, Linodes write). A new name, because
# the old TF_VAR_linode_token line holds a dead token and an operator cannot
# remove a line whose token is gone; tofu ignores that line now.
provider "linode" {
  token = var.linode_retire_token
}

# Empty when a run deletes no Linode (the prod-forge-work delete, #511): the
# provider is then never called.
variable "linode_retire_token" {
  type      = string
  sensitive = true
  default   = ""
}

# CLOUDFLARE_API_TOKEN from apply/retire.env (platform-tofu allowlist): a
# short-lived token from mint-token with Workers Scripts Edit on the account
# and Workers Routes Edit on arcforge.au. Only a run that retires a Worker
# needs it.
provider "cloudflare" {}
