# Names, ids and places only. scripts/vultr/place-keys reads this.
output "placement" {
  description = "Each identity's Vultr user id, ACLs, and the gateway env file and name its key goes into."
  value = {
    for k, i in var.identities : k => {
      user_id  = vultr_user.service[k].id
      acl      = sort(tolist(i.acl))
      env_file = i.env_file
      env_name = i.env_name
    }
  }
}

# The keys. Only place-keys reads this, as root on the gateway, and never
# prints it.
output "api_keys" {
  description = "Each identity's Vultr API key."
  sensitive   = true
  value       = { for k, u in vultr_user.service : k => u.api_key }
}
