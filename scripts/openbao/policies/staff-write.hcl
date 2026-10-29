# People replace child keys. They cannot read them (arcforgelabs/platform#193).
path "secret/data/*" {
  capabilities = ["create", "update", "patch"]
}
path "secret/data/break-glass/*" {
  capabilities = ["deny"]
}
# Vendor parent writes need a separate approver, as reads do.
path "kv-admin/data/*" {
  capabilities = ["create", "update", "patch"]
  control_group = {
    ttl = "5m"
    self_auth_allowed = false
    factor "staff-approval" {
      controlled_capabilities = ["create", "update", "patch"]
      identity {
        group_names = ["staff-approve"]
        approvals = 1
      }
    }
  }
}
