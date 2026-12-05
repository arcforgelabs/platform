# c0test is retired. Keep its empty bucket without keeping the old Gateway.
# The own state of another box must not manage this shared-state resource.
resource "cloudflare_r2_bucket" "retired_c0test" {
  count = local.shared ? 1 : 0

  account_id    = var.account_id
  name          = "c0test-gw-backups"
  location      = "oc"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true
  }
}

# Move only the saved address. Do not copy, recreate or delete the bucket.
# Review the actual shared-state plan before any apply.
moved {
  from = module.gateway["c0test"].module.edge.cloudflare_r2_bucket.backups
  to   = cloudflare_r2_bucket.retired_c0test[0]
}
