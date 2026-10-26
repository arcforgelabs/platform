output "alloy_env" {
  description = "Per host: the /etc/alloy/grafana.env file. Read only by the security-agent Ansible role, never printed."
  value       = local.alloy_env
  sensitive   = true
}

output "security_folder_uid" {
  value = grafana_folder.security.uid
}
