# One destination per log type. The provider SET activates streaming; merely
# creating an R2 bucket does not. Deploy only after the gate in README.md.
resource "tailscale_logstream_configuration" "logs" {
  for_each = toset(["configuration", "network"])

  log_type               = each.key
  destination_type       = "s3"
  url                    = "https://fdc03af65091401927c0557d895df743.r2.cloudflarestorage.com"
  s3_bucket              = "arcforge-tailnet-logs"
  s3_region              = "auto"
  s3_key_prefix          = "${each.key}/"
  s3_authentication_type = "accesskey"
  s3_access_key_id       = var.push_access_key_id
  s3_secret_access_key   = var.push_secret_access_key
  compression_format     = "none"
  upload_period_minutes  = 1
}
