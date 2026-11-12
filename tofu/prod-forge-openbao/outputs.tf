output "linode_id" {
  value = linode_instance.openbao.id
}

output "label" {
  description = "Also the tailnet host name. Ansible reaches it as this name over MagicDNS."
  value       = linode_instance.openbao.label
}

output "firewall_id" {
  value = linode_firewall.openbao.id
}

output "tailnet_key_id" {
  description = "Id of the one-off join key (not the key)."
  value       = tailscale_tailnet_key.join.id
}

output "unseal" {
  description = "The transit unseal box, by label: Linode id, firewall id and public addresses (no key). The addresses are the IP lock of its R2 key (openbao-unseal-r2-writer)."
  value = { for k, v in linode_instance.unseal : k => {
    linode_id   = v.id
    firewall_id = linode_firewall.unseal[k].id
    ipv4        = v.ipv4
    ipv6        = v.ipv6
  } }
}

output "raft_nodes" {
  description = "Additional voters by inventory hostname; public addresses are for R2 IP locks, never SSH. No join key is exposed."
  value = { for k, v in linode_instance.raft_node : k => {
    linode_id   = v.id
    firewall_id = linode_firewall.raft_node[k].id
    ipv4        = v.ipv4
    ipv6        = v.ipv6
  } }
}
