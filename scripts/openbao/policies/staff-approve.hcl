# Staff (Keycloak group staff-approve): approve a waiting read of a vendor
# parent key (control group in platform-gateway.hcl). No access to values.
path "sys/control-group/request" {
  capabilities = ["update"]
}

path "sys/control-group/authorize" {
  capabilities = ["update"]
}

# The Claude link hand-off (platform#221, #531, Samuel's route A): read the
# three header values once, to paste them into Claude's settings
# (handoff-paste.sh). The path is empty outside a hand-off. A narrow exception
# to "staff never read keys back".
path "secret/data/handoff/claude-link" {
  capabilities = ["read"]
}
