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

# KEYCLOAK_CLIENT_ID and KEYCLOAK_CLIENT_SECRET come from
# platform-tofu (apply/staff-keycloak.env). The client is Keycloak's bootstrap
# admin service account `platform-tofu` in the master realm, made at first
# boot; scripts/staff-keycloak/fetch-admin-client.sh copies its secret from the
# host to the gateway over SSH. It signs in with client credentials, so the
# WebAuthn-only browser flows do not apply to it. Only the gateway holds it:
# the gateway's Linode token can already reset root on every Linode, so this
# adds no new power to the gateway.
provider "keycloak" {
  url       = "https://${var.fqdn}:8443"
  realm     = "master"
  base_path = ""
}
