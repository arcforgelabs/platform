# Separate jwt-mint identity group: no staff-write/secret/handoff grants.
# It can satisfy a control group ONLY where mint-parent-approve is named:
# the two exact parent paths in platform-gateway.hcl.
path "sys/control-group/request" { capabilities = ["update"] }
path "sys/control-group/authorize" { capabilities = ["update"] }
path "auth/token/revoke-self" { capabilities = ["update"] }
