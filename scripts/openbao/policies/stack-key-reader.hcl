# The gateway's own OpenBao Agent for stack keys (prod-forge-gateway-stacks,
# platform#756). Root's platform-stack-keys reads one stack's plan or apply
# keys with this token, for platform-tofu. It reads stack keys and nothing
# else: no write, no other mount, no new token.
path "kv-platform/data/stacks/+/plan" { capabilities = ["read"] }
path "kv-platform/data/stacks/+/apply" { capabilities = ["read"] }

# The stock Agent renews only this machine's client certificate.
path "pki-machines/issue/prod-forge-gateway-stacks" { capabilities = ["update"] }

# No default policy: only the Agent's own token lifecycle.
path "auth/token/lookup-self" { capabilities = ["read"] }
path "auth/token/renew-self" { capabilities = ["update"] }
path "auth/token/revoke-self" { capabilities = ["update"] }
