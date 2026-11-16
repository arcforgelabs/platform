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
    aws = {
      source  = "hashicorp/aws"
      version = "6.70.0"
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

# Amazon SES in Sydney for sign-in mail (mail-ses.tf). The credential is a
# one-hour session for the role keycloak-mail-plan or keycloak-mail-apply in
# the mail account, placed by scripts/aws/ses-mail place <plan|apply> as
# TF_VAR_aws_mail_session (base64 of the session JSON, no padding). No
# long-lived AWS key gives this stack its access. With SES off the provider
# makes no call: it never reads the R2 keys that the backend takes from
# AWS_ACCESS_KEY_ID, because the keys below are always explicit.
locals {
  aws_mail_session = var.aws_mail_session == "" ? null : jsondecode(base64decode(
    "${var.aws_mail_session}${substr("===", 0, (4 - length(var.aws_mail_session) % 4) % 4)}"
  ))
}

provider "aws" {
  region     = "ap-southeast-2"
  access_key = try(local.aws_mail_session.AccessKeyId, "unused")
  secret_key = try(local.aws_mail_session.SecretAccessKey, "unused")
  token      = try(local.aws_mail_session.SessionToken, null)

  allowed_account_ids         = var.aws_mail_account_id == "" ? null : [var.aws_mail_account_id]
  skip_credentials_validation = !var.ses_enabled
  skip_requesting_account_id  = !var.ses_enabled
  skip_metadata_api_check     = true

  default_tags {
    tags = { owner = "platform", purpose = "keycloak-mail" }
  }
}
