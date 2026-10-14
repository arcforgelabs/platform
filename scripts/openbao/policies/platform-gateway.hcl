# prod-forge-gateway (cert role prod-forge-gateway): the first client.
#
# It manages secrets engines, secrets and the svc-* policies that later
# clients get. It cannot change sign-in (auth methods and roles), its own
# policy, the default policy, the seal or raw storage. So the gateway cannot
# give itself more than this. A change to sign-in needs a person: a root token
# from the recovery keys (bao operator generate-root), then that token revoked.
path "secret/*" {
  capabilities = ["create", "read", "update", "patch", "delete", "list"]
}

path "sys/mounts" {
  capabilities = ["read"]
}

path "sys/mounts/*" {
  capabilities = ["create", "read", "update", "delete", "list"]
}

path "sys/policies/acl" {
  capabilities = ["list"]
}

path "sys/policies/acl/svc-*" {
  capabilities = ["create", "read", "update", "delete", "list"]
}

path "sys/storage/raft/snapshot" {
  capabilities = ["read"]
}

path "sys/health" {
  capabilities = ["read"]
}

path "sys/raw/*" {
  capabilities = ["deny"]
}

path "sys/storage/raft/snapshot-force" {
  capabilities = ["deny"]
}
