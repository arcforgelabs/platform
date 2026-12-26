# Only the two inputs to an inactive Staff preview. No wildcard, apply,
# list, write, delete, parent policy or default policy.
path "kv-platform/data/stacks/staff-runner/plan" { capabilities = ["read"] }
path "kv-platform/data/stacks/staff-cloud-preview/plan" { capabilities = ["read"] }

# Renew this machine certificate and manage this token only.
path "pki-machines/issue/prod-forge-gateway-preview" { capabilities = ["update"] }
path "auth/token/lookup-self" { capabilities = ["read"] }
path "auth/token/renew-self" { capabilities = ["update"] }
path "auth/token/revoke-self" { capabilities = ["update"] }
