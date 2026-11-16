terraform {
  required_version = "1.13.1"

  required_providers {
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "5.27.0"
    }
    keycloak = {
      source  = "keycloak/keycloak"
      version = "5.10.0"
    }
  }

  # State in its own R2 bucket (tofu/bootstrap/README.md, Add a stack).
  backend "s3" {
    bucket = "arcforge-platform-tfstate-keycloak"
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
  # secrets/tofu-state/keycloak.sops.yaml; platform-tofu decrypts it on the
  # gateway and passes it as TF_VAR_state_passphrase.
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

# CLOUDFLARE_API_TOKEN comes from platform-tofu (plan/ or apply/keycloak.env).
provider "cloudflare" {}

# The admin API, over the tailnet only (tailscale serve on the box; the
# public tunnel does not carry /admin/). KEYCLOAK_CLIENT_ID and
# KEYCLOAK_CLIENT_SECRET come from platform-tofu: a service client in the
# arcforge realm (README, Credentials). The existing deployment owner alone
# selects master authentication for the explicit bootstrap migration.
provider "keycloak" {
  url           = var.admin_url
  realm         = var.management_auth_realm
  client_id     = var.management_client_id
  client_secret = var.management_client_secret
  # Do not let a stale env-file access token bypass the selected client.
  access_token = ""
}
