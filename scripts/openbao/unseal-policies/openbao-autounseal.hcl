# The main OpenBao's transit seal token on the unseal box
# prod-forge-openbao-unseal (platform#675). Encrypt and decrypt with the one
# transit key, and keep its own token alive. Nothing else: no key read, no
# rotate, no export, no other key.
path "transit/encrypt/openbao-autounseal" {
  capabilities = ["update"]
}
path "transit/decrypt/openbao-autounseal" {
  capabilities = ["update"]
}
path "auth/token/renew-self" {
  capabilities = ["update"]
}
path "auth/token/lookup-self" {
  capabilities = ["read"]
}
