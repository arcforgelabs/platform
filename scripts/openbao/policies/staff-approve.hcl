# This group can review and approve. It grants no access to secret values.
path "sys/control-group/request" {
  capabilities = ["update"]
}
path "sys/control-group/authorize" {
  capabilities = ["update"]
}
