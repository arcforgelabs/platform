# Dormant source for the short-lived gateway requester. This mount has only
# non-secret, immutable records tied to an exact Reef job.
path "reef-support/data/jobs/cw42km/*" {
  capabilities = ["create", "read"]
  control_group = {
    ttl = "5m"
    self_auth_allowed = false
    factor "reef_staff" {
      controlled_capabilities = ["read"]
      identity {
        group_names = ["reef-support-approvers"]
        approvals = 1
      }
    }
  }
}

path "reef-support/metadata/jobs/cw42km/*" {
  capabilities = ["delete"]
}

path "sys/control-group/request" {
  capabilities = ["update"]
}
