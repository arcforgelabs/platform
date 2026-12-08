# A module: the root stack (tofu/customers) sets the providers and the
# encrypted backend.
terraform {
  required_version = "1.13.1"

  required_providers {
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = ">= 5.27.0, <= 5.29.0"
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
  }
}
