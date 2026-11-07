# Aegis on prod-arc-maint-01 (#848): separate machine enrollment only.
# No secret stores, vendor parents, Haven identity or SSH signing grants.
# The existing stock Agent renews only this machine's client certificate.
path "pki-machines/issue/prod-arc-maint-01" {
  capabilities = ["update"]
}

# No default policy: explicitly retain only the Agent's own token lifecycle.
path "auth/token/lookup-self" {
  capabilities = ["read"]
}
path "auth/token/renew-self" {
  capabilities = ["update"]
}
path "auth/token/revoke-self" {
  capabilities = ["update"]
}
