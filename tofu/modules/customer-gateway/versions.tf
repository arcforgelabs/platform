# A module: the root stack (tofu/customers) sets the providers and the
# encrypted backend.
terraform {
  required_version = "1.13.1"

  required_providers {
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "5.28.0"
    }
    linode = {
      source  = "linode/linode"
      version = "4.7.0"
    }
    tailscale = {
      source  = "tailscale/tailscale"
      version = "0.29.2"
    }
  }
}
