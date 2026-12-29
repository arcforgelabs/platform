# Staff (Keycloak group staff-approve): approve a waiting read of a vendor
# parent key (control group in platform-gateway.hcl). No access to values.
path "sys/control-group/request" {
  capabilities = ["update"]
}

path "sys/control-group/authorize" {
  capabilities = ["update"]
}
