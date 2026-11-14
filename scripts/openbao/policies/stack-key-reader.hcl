# Gateway Agent only. This token never enters a plan unit. Root brokers an
# exact, single-use, 60-second wrapped response after platform-plan-gate.
path "kv-platform/data/stacks/+/plan" { capabilities = ["read"] }
path "kv-platform/data/stacks/+/apply" { capabilities = ["read"] }
path "pki-machines/issue/prod-forge-gateway-stacks" { capabilities = ["update"] }

path "auth/token/revoke-self" { capabilities = ["update"] }
