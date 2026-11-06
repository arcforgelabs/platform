output "hostname" {
  value = linode_instance.gateway.label
}
output "linode_id" {
  value = linode_instance.gateway.id
}
output "public_ips" {
  value = [one(linode_instance.gateway.ipv4), split("/", linode_instance.gateway.ipv6)[0]]
}
