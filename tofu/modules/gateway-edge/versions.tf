# Providers and encrypted state belong to the calling root stack.
terraform {
  required_version = "1.13.1"
  required_providers {
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = ">= 5.27.0, <= 5.29.0"
    }
  }
}
