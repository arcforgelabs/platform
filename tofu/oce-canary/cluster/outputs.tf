output "cluster_name" {
  value = azurerm_kubernetes_cluster.canary.name
}

output "oidc_issuer_url" {
  value = azurerm_kubernetes_cluster.canary.oidc_issuer_url
}

output "node_resource_group" {
  value = azurerm_kubernetes_cluster.canary.node_resource_group
}
