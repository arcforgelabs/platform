output "bucket" {
  description = "The bucket the docs workflow uploads to."
  value       = cloudflare_r2_bucket.site.name
}

output "worker" {
  description = "The Worker that serves the bucket."
  value       = cloudflare_workers_script.router.script_name
}

output "url" {
  description = "The docs address, once serve_hostname is true."
  value       = var.serve_hostname ? "https://${var.hostname}/" : null
}
