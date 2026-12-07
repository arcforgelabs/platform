# Authentication receipt only. No provider, shell, parent approval or secret right.
path "auth/token/revoke-self" { capabilities = ["update"] }
