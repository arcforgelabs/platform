# For a short mint-job role in arcforgelabs/platform#215 step 4.3.
# No staff group or gateway cert gets this policy. Narrow each job to its parent.
path "kv-admin/data/*" {
  capabilities = ["read"]
  control_group = {
    ttl = "5m"
    self_auth_allowed = false
    factor "staff-approval" {
      controlled_capabilities = ["read"]
      identity {
        group_names = ["staff-approve"]
        approvals = 1
      }
    }
  }
}
