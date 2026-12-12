# The named Staff entity can approve or revoke its short-lived token.
path "sys/control-group/authorize" {
  capabilities = ["update"]
}

path "auth/token/revoke-self" {
  capabilities = ["update"]
}
