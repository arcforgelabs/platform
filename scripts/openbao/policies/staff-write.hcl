# Staff (auth/jwt-staff role staff, Keycloak group staff-write): people put
# and replace keys. They cannot read them back (platform#193, #220).
path "secret/data/*" {
  capabilities = ["create", "update", "patch"]
}

path "secret/metadata/*" {
  capabilities = ["list"]
}

# The canary (init.sh): no one reads or writes it.
path "secret/data/break-glass/*" {
  capabilities = ["deny"]
}

path "secret/metadata/break-glass/*" {
  capabilities = ["deny"]
}
