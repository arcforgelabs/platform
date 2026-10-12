terraform {
  required_version = "1.12.6"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "5.7.0"
    }
  }

  backend "azurerm" {
    resource_group_name  = "rg-oce-canary"
    storage_account_name = "arcforgeocecanarytf"
    container_name       = "tfstate"
    key                  = "oce-canary/cluster.tfstate"
    use_azuread_auth     = true
  }
}

provider "azurerm" {
  features {}
  subscription_id                 = var.subscription_id
  resource_provider_registrations = "none"
}
