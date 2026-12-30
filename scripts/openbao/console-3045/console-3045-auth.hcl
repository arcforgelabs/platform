# Receipt only. No secret, deployment or gateway permissions.
path "auth/token/revoke-self" { capabilities = ["update"] }
