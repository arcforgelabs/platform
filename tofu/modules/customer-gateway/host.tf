# Preserve the existing customer names, sizes, tags and first-boot behavior.
module "host" {
  source                 = "../gateway-host"
  hostname               = local.host
  tags                   = ["customer", "env:prod", "role:gw", "client:${var.client_id}"]
  tailnet_tag            = "tag:customer"
  gateway_ssh_public_key = var.gateway_ssh_public_key
  region                 = var.region
  instance_type          = var.instance_type
  image                  = var.image
  tailscale_version      = var.tailscale_version
}

# Preserve existing state addresses. Do not recreate customer hosts or keys.
moved {
  from = tailscale_tailnet_key.join
  to   = module.host.tailscale_tailnet_key.join
}
moved {
  from = linode_firewall.gateway
  to   = module.host.linode_firewall.gateway
}
moved {
  from = linode_instance.gateway
  to   = module.host.linode_instance.gateway
}
