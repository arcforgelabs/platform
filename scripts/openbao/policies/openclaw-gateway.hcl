# The central Ansible job reads provider values once per deploy.
# This is not a customer host identity (arcforgelabs/platform#221).
path "secret/data/customers/+/provider" {
  capabilities = ["read"]
}
