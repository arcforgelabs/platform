# Named administrator for the temporary #2059 access recovery.
# Retire this policy after the replacement identity route is working.
path "*" {
  capabilities = ["create", "read", "update", "patch", "delete", "list", "scan", "sudo"]
}
