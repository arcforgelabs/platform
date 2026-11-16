output "bucket" {
  description = "The bucket the website workflow uploads to."
  value       = local.bucket
}

output "worker" {
  description = "The Worker that serves the bucket and takes the forms."
  value       = cloudflare_workers_script.site.script_name
}

output "database" {
  description = "The D1 database that holds the leads."
  value       = cloudflare_d1_database.leads.name
}

output "preview_url" {
  description = "The test address, once serve_preview is true."
  value       = var.serve_preview ? "https://${var.preview_hostname}/" : null
}

output "url" {
  description = "The real address, once serve_apex is true."
  value       = var.serve_apex ? "https://${var.zone_name}/" : null
}
