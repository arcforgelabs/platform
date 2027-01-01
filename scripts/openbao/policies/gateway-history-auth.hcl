# Authentication receipt only. No role execution, parent approval, or secret access.
path "auth/token/revoke-self" { capabilities = ["update"] }
