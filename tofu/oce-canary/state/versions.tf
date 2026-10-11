terraform {
  required_version = "1.12.6"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "5.7.0"
    }
  }

  # The state stack keeps its own state in the container it makes. The first
  # apply runs with backend_override.tf (local state), then migrates; see
  # ../README.md.
  backend "azurerm" {
    resource_group_name  = "rg-oce-canary"
    storage_account_name = "arcforgeocecanarytf"
    container_name       = "tfstate"
    key                  = "oce-canary/state.tfstate"
    use_azuread_auth     = true
  }
}

provider "azurerm" {
  features {}
  subscription_id = var.subscription_id
  # The service principal's roles stop at the resource group; the providers
  # were registered by the bootstrap window (infrastructure azure_window.py).
  resource_provider_registrations = "none"
}
