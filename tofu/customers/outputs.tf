# Ids and host names only, keyed by box ID. The Ansible inventory for the
# openclaw-gateway role reads this list. account is the customer file. Each
# state lists only its own boxes: the own state of a box lists that one box.
output "gateways" {
  value = {
    for k, g in merge(module.gateway, module.team_server, module.team_cloud) : k => {
      account           = g.account
      hostname          = g.hostname
      widget_hostname   = g.widget_hostname
      voice_hostname    = try(g.voice_hostname, "")
      hooks_hostname    = try(g.hooks_hostname, "")
      host              = k == "cw42km" ? vultr_instance.reef_move[k].label : g.host
      ssh_hostname      = k == "cw42km" ? local.reef_move_ssh : g.ssh_hostname
      ssh_ca_key        = g.ssh_ca_public_key
      support_open      = g.support_open
      support_expiry    = g.support_ssh_expiry
      ssh_group_support = contains(local.support_ssh_boxes, k)
      linode_id         = g.linode_id
      server_id         = k == "cw42km" ? vultr_instance.reef_move[k].id : try(g.server_id, null)
      public_ips        = k == "cw42km" ? [vultr_instance.reef_move[k].main_ip] : g.public_ips
      tunnel_id         = k == "cw42km" ? cloudflare_zero_trust_tunnel_cloudflared.reef_move[k].id : g.tunnel_id
      access_app_id     = g.access_app_id
      access_aud        = g.access_aud
      backup_bucket     = g.backup_bucket
    }
  }
}

# Never printed (see the module's host_secrets).
output "host_secrets" {
  sensitive = true
  value = {
    for k, g in merge(module.gateway, module.team_server, module.team_cloud) : k => merge(
      k == "cw42km" ? { tunnel_token = base64encode(jsonencode({
        a = var.account_id
        t = cloudflare_zero_trust_tunnel_cloudflared.reef_move[k].id
        s = random_bytes.reef_move[k].base64
      })) } : g.host_secrets,
      k == "b2ka0z" && local.rehearsal_ssh_email != null ? { ssh_support_email = local.rehearsal_ssh_email } : {},
    )
  }
}

# Never printed. platform-customer-gateway gives it to cloudflared through
# the environment of one Ansible run. Only the shared state
# holds it; the own state of a box has no value here.
output "build_service_token" {
  sensitive = true
  value = local.shared ? {
    client_id     = cloudflare_zero_trust_access_service_token.build[0].client_id
    client_secret = cloudflare_zero_trust_access_service_token.build[0].client_secret
  } : null
}
