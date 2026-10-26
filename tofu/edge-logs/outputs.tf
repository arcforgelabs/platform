output "bucket" {
  description = "The edge logs bucket. Prefixes: access_requests/, firewall_events/, http_requests/, each with a folder per day."
  value       = cloudflare_r2_bucket.logs.name
}

output "s3_endpoint" {
  description = "The R2 S3 address for rclone on wazuh-1."
  value       = "https://${var.account_id}.r2.cloudflarestorage.com"
}

# The reader key pair for wazuh-1. OpenTofu never prints a sensitive output.
# The deploy step moves it into wazuh-1's SOPS file (README.md, After apply).
output "wazuh_reader" {
  description = "S3 key pair of wazuh-1's read-only token (token id, SHA-256 of the token value)."
  sensitive   = true
  value = length(cloudflare_account_token.wazuh_read) == 0 ? null : {
    access_key_id     = cloudflare_account_token.wazuh_read[0].id
    secret_access_key = sha256(cloudflare_account_token.wazuh_read[0].value)
  }
}
