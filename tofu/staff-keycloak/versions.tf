terraform {
  required_version = "1.13.1"

  required_providers {
    keycloak = {
      source  = "keycloak/keycloak"
      version = "5.10.0"
    }
  }

  # State in its own R2 bucket (tofu/bootstrap/README.md, Add a stack).
  backend "s3" {
    bucket = "arcforge-platform-tfstate-staff-keycloak"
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

  # The state holds no private key (Keycloak makes and keeps the realm keys),
  # but it is the map of the door to every Linode, so the stack is class
  # `main`: never planned from a pull request.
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

# The provider signs in from platform-tofu's env (apply/staff-keycloak.env):
# - First apply only: KEYCLOAK_CLIENT_ID and KEYCLOAK_CLIENT_SECRET, the
#   bootstrap admin service account `platform-tofu`, made at first boot and
#   copied over SSH by scripts/staff-keycloak/fetch-admin-client.sh. Client
#   credentials, so the WebAuthn-only browser flows do not apply to it.
#   scripts/staff-keycloak/lock-down.sh deletes it after that apply.
# - Every later apply: KEYCLOAK_ACCESS_TOKEN, a 15-minute token that a master
#   admin makes with a YubiKey sign-in (scripts/staff-keycloak/admin-token.py).
# So between applies prod-forge-gateway holds nothing that opens this
# Keycloak (Samuel, 26 Oct 2026).
provider "keycloak" {
  url       = "https://${var.fqdn}:8443"
  realm     = "master"
  base_path = ""
}
