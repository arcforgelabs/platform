# Inert source contract. Not in configure-staff.sh's policies/*.hcl glob.
# Do not activate a cert role before the native token lifecycle is complete.
path "kv-admin/data/platform/stack-write" {
  capabilities = ["read"]
  control_group = {
    ttl = "5m"
    factor "staff-approval" {
      controlled_capabilities = ["read"]
      identity {
        group_names = ["staff-approve"]
        approvals = 1
      }
    }
  }
}
