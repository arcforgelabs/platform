terraform {
  required_version = "1.12.6"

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

  # Until GitOps 2 (platform#17) brings the R2 state bucket, the state is a
  # local file on prod-forge-gateway, outside every checkout.
  # scripts/tofu-openbao-gateway.sh mounts /var/lib/arcforge/tofu-state/prod-forge-openbao
  # at /state. When the bucket exists, change this block and run
  # `init -migrate-state`.
  backend "local" {
    path          = "/state/terraform.tfstate"
    workspace_dir = "/state/workspaces"
  }

  # OpenTofu encrypts the state and every saved plan. The passphrase is a
  # root-only file on the gateway (made by scripts/openbao/gateway-bootstrap.sh,
  # with a SOPS copy in secrets/tofu/). Plain-text state is refused.
  encryption {
    key_provider "pbkdf2" "state" {
      passphrase = trimspace(file(var.state_passphrase_file))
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

# The token is the gateway's Linode provisioner token. It is read from a file
# that the wrapper mounts read-only; it never goes in an environment variable.
provider "linode" {
  token = trimspace(file(var.linode_token_file))
}

# The gateway's "gateway-authkeys" OAuth client (scope auth_keys). Its secret
# has the form tskey-client-<client id>-<secret part>, so the client id is read
# from it.
provider "tailscale" {
  oauth_client_id     = regex("^tskey-client-([A-Za-z0-9]+)-", trimspace(file(var.tailscale_oauth_file)))[0]
  oauth_client_secret = trimspace(file(var.tailscale_oauth_file))
  tailnet             = "-"
}
