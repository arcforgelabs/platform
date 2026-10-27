output "bucket" {
  description = "The edge logs bucket. Prefixes: access_requests/, audit_logs_v2/, firewall_events/, http_requests/, each with a folder per day."
  value       = var.bucket_name
}

output "s3_endpoint" {
  description = "The R2 S3 address for rclone on wazuh-1."
  value       = "https://${var.account_id}.r2.cloudflarestorage.com"
}
