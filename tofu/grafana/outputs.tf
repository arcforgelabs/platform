output "alloy_env" {
  description = "Per host: the /etc/alloy/grafana.env file. Read only by the security-agent Ansible role, never printed."
  value       = local.alloy_env
  sensitive   = true
}

output "security_folder_uid" {
  value = grafana_folder.security.uid
}

output "box_status_read" {
  description = "The console's Grafana read for box status: query URL, user and token, as one JSON line. Placed in apply/console.env by `platform-console box-status-values`, never printed."
  value = jsonencode({
    url   = "${data.grafana_cloud_stack.this.prometheus_url}/api/prom"
    user  = tostring(data.grafana_cloud_stack.this.prometheus_user_id)
    token = grafana_cloud_access_policy_token.box_status_read.token
  })
  sensitive = true
}
