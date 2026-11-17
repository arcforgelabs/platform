terraform {
  required_version = "1.13.1"

  required_providers {
    grafana = {
      source  = "grafana/grafana"
      version = "4.47.0"
    }
  }

  # State in its own R2 bucket (tofu/bootstrap/README.md, Add a stack).
  backend "s3" {
    bucket = "arcforge-platform-tfstate-grafana"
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

  # The state holds each host's Grafana Cloud push token, so it is
  # encrypted and the stack is class main: never planned from a pull request.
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

# GRAFANA_AUTH: a Grafana service account token for the arcforgelabs stack,
# role limited to alerting and folders, plus the three IRM roles in
# README.md (Permissions) before irm_enabled is true
# (kv/infra/grafana/tofu later; now apply/grafana.env on the gateway).
# GRAFANA_CLOUD_ACCESS_POLICY_TOKEN: a Grafana Cloud access policy token with
# stacks:read and accesspolicies:read/write/delete only, to make the
# per-host Alloy tokens (apply/grafana.env). plan/grafana.env has its own
# token with read scopes only (README.md, Read-only plan login).
#
# oncall_url: the IRM (OnCall) API address of this stack, from the IRM plugin
# settings (jsonData.onCallApiUrl, read 17 Nov 2026). Not secret. The IRM
# resources use it with the same service account token (GRAFANA_AUTH); no
# OnCall API token is set, so personal notification rules stay out of code
# (irm.tf).
provider "grafana" {
  url        = "https://arcforgelabs.grafana.net"
  oncall_url = "https://oncall-prod-us-central-0.grafana.net/oncall"
}
