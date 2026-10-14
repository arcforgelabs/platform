output "state_buckets" {
  value = { for stack, bucket in cloudflare_r2_bucket.state : stack => bucket.name }
}

output "deploy_log_bucket" {
  value = cloudflare_r2_bucket.deploy_log.name
}

output "s3_endpoint" {
  value = "https://${var.account_id}.r2.cloudflarestorage.com"
}
