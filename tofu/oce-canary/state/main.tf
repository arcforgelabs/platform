variable "subscription_id" {
  type        = string
  description = "openclaw-enterprise-prod"
  default     = "e1e33390-4112-4af3-9981-d5b81be6a3a5"
}

variable "operator_ip_ranges" {
  type        = list(string)
  description = "Where OpenTofu runs: prod-forge-gateway's public egress."
  default     = ["194.195.127.214"]
}

data "azurerm_resource_group" "canary" {
  name = "rg-oce-canary"
}

# OpenTofu state for the canary stacks. Entra ID only (no shared keys), and
# reachable only from the gateway. Versioning and soft delete let a bad
# apply's state be recovered.
resource "azurerm_storage_account" "tfstate" {
  name                              = "arcforgeocecanarytf"
  resource_group_name               = data.azurerm_resource_group.canary.name
  location                          = data.azurerm_resource_group.canary.location
  account_tier                      = "Standard"
  account_replication_type          = "ZRS"
  account_kind                      = "StorageV2"
  min_tls_version                   = "TLS1_2"
  https_traffic_only_enabled        = true
  shared_access_key_enabled         = false
  default_to_oauth_authentication   = true
  allow_nested_items_to_be_public   = false
  infrastructure_encryption_enabled = true

  blob_properties {
    versioning_enabled = true

    delete_retention_policy {
      days = 30
    }

    container_delete_retention_policy {
      days = 30
    }
  }

  network_rules {
    default_action = "Deny"
    ip_rules       = var.operator_ip_ranges
    bypass         = ["AzureServices"]
  }

  tags = data.azurerm_resource_group.canary.tags
}

resource "azurerm_storage_container" "tfstate" {
  name                  = "tfstate"
  storage_account_id    = azurerm_storage_account.tfstate.id
  container_access_type = "private"
}

output "storage_account" {
  value = azurerm_storage_account.tfstate.name
}
