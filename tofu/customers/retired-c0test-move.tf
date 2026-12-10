# Move only the saved address. Do not copy, recreate or delete the bucket.
# Review the actual shared-state plan before any apply.
moved {
  from = module.gateway["c0test"].module.edge.cloudflare_r2_bucket.backups
  to   = cloudflare_r2_bucket.retired_c0test[0]
}
