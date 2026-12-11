# Off-gateway custody for the gateway stack's encrypted snapshots and receipts.
# Keep both object types under the same retention rule.
resource "cloudflare_r2_bucket" "gateway_state_recovery" {
  account_id    = var.account_id
  name          = "arcforge-platform-gateway-state-recovery"
  location      = "oc"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true
  }
}

resource "cloudflare_r2_bucket_lock" "gateway_state_recovery" {
  account_id  = var.account_id
  bucket_name = cloudflare_r2_bucket.gateway_state_recovery.name

  rules = [{
    id      = "retain-400-days"
    enabled = true
    prefix  = ""
    condition = {
      type            = "Age"
      max_age_seconds = 400 * 24 * 60 * 60
    }
  }]

  lifecycle {
    prevent_destroy = true
  }
}
