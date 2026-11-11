# Preserve the existing customer names, sizes and tags. No tailnet
# (platform#986): the tunnel starts at first boot and is the only way in, for
# customers and for the gateway's build runs alike. An existing host keeps
# its first-boot data (gateway-host ignores metadata changes).
module "host" {
  source   = "../gateway-host"
  hostname = local.host
  # client: is the account. A second box of the account adds box:, so the
  # tags of a first box stay as they were.
  tags                   = concat(["customer", "env:prod", "role:gw", "client:${var.client_id}"], local.box_id == var.client_id ? [] : ["box:${local.box_id}"])
  tunnel_token           = module.edge.host_secrets.tunnel_token
  gateway_ssh_public_key = var.gateway_ssh_public_key
  region                 = var.region
  instance_type          = var.instance_type
  image                  = var.image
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
