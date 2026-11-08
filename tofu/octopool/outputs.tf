output "database_id" {
  value       = cloudflare_d1_database.octopool.id
  description = "Public resource ID used only by the fixed gateway migration job."
}
output "url" {
  value = var.serve_hostname ? "https://octopool.arcforge.au" : null
}
