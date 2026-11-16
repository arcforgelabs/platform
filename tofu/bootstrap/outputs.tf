output "state_buckets" {
  value = { for stack, bucket in cloudflare_r2_bucket.state : stack => bucket.name }
}

output "website_bucket" {
  value = cloudflare_r2_bucket.website.name
}

output "docs_site_bucket" {
  value = cloudflare_r2_bucket.docs_site.name
}

output "deploy_log_bucket" {
  value = cloudflare_r2_bucket.deploy_log.name
}

output "s3_endpoint" {
  value = "https://${var.account_id}.r2.cloudflarestorage.com"
}

output "wazuh_archive_bucket" {
  value = cloudflare_r2_bucket.wazuh_archive.name
}
