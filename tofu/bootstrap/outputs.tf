output "state_bucket" {
  value = cloudflare_r2_bucket.state.name
}

output "deploy_log_bucket" {
  value = cloudflare_r2_bucket.deploy_log.name
}

output "s3_endpoint" {
  value = "https://${var.account_id}.r2.cloudflarestorage.com"
}
