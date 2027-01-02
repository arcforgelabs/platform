mock_provider "cloudflare" {}
variables {
  account_id = "00000000000000000000000000000000"
  google_idp = "11111111-1111-1111-1111-111111111111"
  operator   = "operator@arcforge.au"
  target = {
    host      = "prod-gw-b00001-01"
    ip        = "192.0.2.1"
    tunnel_id = "22222222-2222-2222-2222-222222222222"
    server_id = "33333333-3333-3333-3333-333333333333"
  }
}
run "exact" {
  command = plan
  assert {
    condition = (
      cloudflare_zero_trust_tunnel_cloudflared_route.admin.network == "192.0.2.1/32" &&
      cloudflare_zero_trust_tunnel_cloudflared_route.admin.tunnel_id == var.target.tunnel_id &&
      cloudflare_zero_trust_access_infrastructure_target.admin.ip.ipv4.ip_addr == var.target.ip &&
      cloudflare_zero_trust_access_application.admin.target_criteria[0].require.tags.instance[0] == var.target.server_id &&
      cloudflare_zero_trust_access_application.admin.target_criteria[0].port == 2222 &&
      cloudflare_zero_trust_access_application.admin.session_duration == "15m" &&
      length(cloudflare_zero_trust_access_application.admin.policies) == 1 &&
      one(cloudflare_zero_trust_access_application.admin.policies[0].include).email.email == var.operator &&
      one(cloudflare_zero_trust_access_application.admin.policies[0].require).login_method.id == var.google_idp &&
      one(cloudflare_zero_trust_access_application.admin.policies[0].connection_rules.ssh.usernames) == "arcforge" &&
      !cloudflare_zero_trust_access_application.admin.policies[0].connection_rules.ssh.allow_email_alias
    )
    error_message = "Scope Access to a single route, generation, operator, identity provider and Unix user."
  }
}
