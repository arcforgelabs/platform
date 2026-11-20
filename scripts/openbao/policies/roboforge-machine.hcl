# RoboForge on prod-gw-c235hc-01 (#1585): separate machine and operator identity.
# No secret stores, vendor parents or Haven identity/signing grants.
# The existing stock Agent renews only this machine's client certificate.
path "pki-machines/issue/prod-gw-c235hc-01" {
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

# Only its own five-minute SSH role; CA and role administration stay staff-owned.
path "ssh-operators/sign/roboforge" {
  capabilities = ["update"]
}
path "ssh-operators/public_key" {
  capabilities = ["read"]
}
