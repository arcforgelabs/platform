# The OpenBao host's own snapshot job (cert role openbao-snapshot). Read a
# snapshot; restore is an update on the same path, so it is not allowed.
path "sys/storage/raft/snapshot" {
  capabilities = ["read"]
}
