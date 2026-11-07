# Providers and encrypted state belong to the calling root stack.
terraform {
  required_version = "1.13.1"
  required_providers {
    random = {
      source  = "hashicorp/random"
      version = "3.7.2"
    }
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "5.27.0"
    }
  }
}
