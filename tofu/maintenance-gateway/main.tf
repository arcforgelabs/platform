# Bootstrap only. Edge, runtime and bounded certificate access follow in #848.
# This stack is not registered for automatic apply.
module "host" {
  source                 = "../modules/gateway-host"
  hostname               = "prod-arc-maint-01"
  tags                   = ["internal", "env:prod", "role:maint"]
  tailnet_tag            = "tag:maint-gateway"
  instance_type          = "g6-standard-2"
  gateway_ssh_public_key = var.gateway_ssh_public_key
}
output "hostname" {
  value = module.host.hostname
}
output "linode_id" {
  value = module.host.linode_id
}
