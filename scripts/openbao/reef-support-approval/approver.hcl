# A dedicated OIDC role grants only native approval and self-revoke.
path "sys/control-group/authorize" {
  capabilities = ["update"]
}

path "auth/token/revoke-self" {
  capabilities = ["update"]
}
