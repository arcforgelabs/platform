# prod-forge-gateway (cert role prod-forge-gateway): the first client.
#
# It manages its own svc-* secrets engines and svc-* policies, and secrets
# under secret/. It cannot change sign-in (auth methods and roles), its own
# policy, the default policy, other mounts' settings, the seal or raw
# storage. So the gateway cannot give itself more than this, and it cannot
# make the audit log record secrets in clear text (a mount's
# audit_non_hmac_* settings are set by tuning it). A change to sign-in needs a
# person: a root token from the recovery key (bao operator generate-root),
# revoked after use. scripts/openbao/test-local.sh checks these rules.
path "secret/*" {
  capabilities = ["create", "read", "update", "patch", "delete", "list"]
}

# The canary (platform#185, #193): scripts/openbao/init.sh puts one secret
# under secret/break-glass/. No job reads it. Wazuh pages on any request to
# that path, and this deny makes a gateway that tries fail as well.
path "secret/data/break-glass" {
  capabilities = ["deny"]
}

path "secret/data/break-glass/*" {
  capabilities = ["deny"]
}

path "secret/metadata/break-glass" {
  capabilities = ["deny"]
}

path "secret/metadata/break-glass/*" {
  capabilities = ["deny"]
}

path "sys/mounts" {
  capabilities = ["read"]
}

# Only engines the gateway mounts itself, named svc-*.
path "sys/mounts/svc-*" {
  capabilities = ["create", "read", "update", "delete"]
}

# No tuning of any other secrets engine (secret/, sys/, cubbyhole/ ...).
path "sys/mounts/+/tune" {
  capabilities = ["deny"]
}

# No tuning or change of any auth mount, by either API path.
path "sys/mounts/auth/*" {
  capabilities = ["deny"]
}

path "sys/auth/*" {
  capabilities = ["deny"]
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
