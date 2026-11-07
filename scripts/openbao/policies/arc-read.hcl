# Arc on prod-arc-haven (cert role prod-arc-haven, a pki-machines/ client
# certificate): reads its own keys under secret/arc/ and nothing else
# (platform#220, #508). The gateway writes them there; Arc cannot write, list
# other paths or read the canary.
path "secret/data/arc/*" {
  capabilities = ["read"]
}

# The OpenBao Agent on Haven renews Arc's certificate before it ends. The pki
# role issues only the name prod-arc-haven, so a new certificate gives no
# more than the one it replaces.
path "pki-machines/issue/prod-arc-haven" {
  capabilities = ["update"]
}

# #781: short-lived gateway user certificates, not host certificates or CA/role administration.
# OpenBao fixes the sole principal and five-minute maximum in the root-owned role.
path "ssh-operators/sign/openclaw" {
  capabilities = ["update"]
}
path "ssh-operators/public_key" {
  capabilities = ["read"]
}
