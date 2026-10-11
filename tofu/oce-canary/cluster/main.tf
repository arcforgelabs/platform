data "azurerm_resource_group" "canary" {
  name = "rg-oce-canary"
}

data "azurerm_client_config" "current" {}

# The OCE canary (business#78, platform#19). Free control plane tier: no
# uptime SLA, which the canary does not need.
resource "azurerm_kubernetes_cluster" "canary" {
  name                = "aks-oce-canary"
  resource_group_name = data.azurerm_resource_group.canary.name
  location            = data.azurerm_resource_group.canary.location
  dns_prefix          = "oce-canary"
  node_resource_group = "rg-oce-canary-nodes"
  kubernetes_version  = var.kubernetes_version
  sku_tier            = "Free"

  automatic_upgrade_channel = "patch"
  node_os_upgrade_channel   = "NodeImage"

  # Entra ID sign-in only, with Azure RBAC; no local admin kubeconfig exists.
  local_account_disabled = true
  azure_active_directory_role_based_access_control {
    tenant_id          = data.azurerm_client_config.current.tenant_id
    azure_rbac_enabled = true
  }

  # Workload identity for later (OpenBao, OCE service accounts).
  oidc_issuer_enabled       = true
  workload_identity_enabled = true

  api_server_access_profile {
    authorized_ip_ranges = var.operator_ip_ranges
  }

  default_node_pool {
    name                        = "control"
    vm_size                     = var.control_vm_size
    node_count                  = 1
    os_sku                      = "AzureLinux"
    temporary_name_for_rotation = "controltmp"
    node_labels = {
      "oce-role" = "control"
    }

    upgrade_settings {
      max_surge = "1"
    }
  }

  # Both pools are declared here; no automatic node provisioning.
  node_provisioning_profile {
    mode = "Manual"
  }

  identity {
    type = "SystemAssigned"
  }

  # Cilium enforces NetworkPolicies, which OCE requires.
  network_profile {
    network_plugin      = "azure"
    network_plugin_mode = "overlay"
    network_data_plane  = "cilium"
    network_policy      = "cilium"
    load_balancer_sku   = "standard"
    outbound_type       = "loadBalancer"
  }

  tags = data.azurerm_resource_group.canary.tags
}

resource "azurerm_kubernetes_cluster_node_pool" "agents" {
  name                  = "agents"
  kubernetes_cluster_id = azurerm_kubernetes_cluster.canary.id
  vm_size               = var.agents_vm_size
  node_count            = 1
  os_sku                = "AzureLinux"
  mode                  = "User"
  node_labels = {
    "oce-role" = "agents"
  }

  # The subscription allows 10 vCPUs in the region: 2 (control) + 4 (agents)
  # + one 4 vCPU surge node during upgrades.
  upgrade_settings {
    max_surge = "1"
  }

  tags = data.azurerm_resource_group.canary.tags
}
