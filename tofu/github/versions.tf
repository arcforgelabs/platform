terraform {
  required_version = "1.13.1"

  required_providers {
    github = {
      source  = "integrations/github"
      version = "6.13.0"
    }
  }

  # State in the bootstrap stack's R2 bucket (tofu/bootstrap/README.md).
  backend "s3" {
    bucket = "arcforge-platform-tfstate-github"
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
  # secrets/tofu-state/github.sops.yaml; platform-tofu decrypts it on the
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

provider "github" {
  owner = "arcforgelabs"
  # GITHUB_TOKEN comes from platform-tofu: a GitHub App token with
  # administration read for a plan and write for an apply. The App must be
  # installed on every repository this stack manages (platform and security).
}
