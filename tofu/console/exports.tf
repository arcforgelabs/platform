# Plain box exports (platform#1052, docs/plans/agent-backup-import.md). The
# backup runner on prod-forge-gateway sends each export archive in parts
# through the runner API (ui/worker/runner.ts), and a box's Owner or Admin
# downloads it for one day (ui/worker/routes/backups.ts). The bucket and its
# 2-day delete rule are in tofu/bootstrap: they need an account-wide R2
# right that this stack's keys do not hold.
#
# Off until box_exports is true, after the bootstrap apply made the bucket.
# Without the binding, Export and its upload answer 404.

variable "box_exports" {
  type        = bool
  description = "Bind the export bucket arcforge-box-exports (tofu/bootstrap) to the Worker as BOX_EXPORTS."
  default     = false
}

locals {
  export_bindings = var.box_exports ? [
    { type = "r2_bucket", name = "BOX_EXPORTS", bucket_name = "arcforge-box-exports" },
  ] : []
}
