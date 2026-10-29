# The customers apply writes provider values. It cannot read or list them.
# Use this policy alone, without platform-gateway (arcforgelabs/platform#221).
path "secret/data/customers/+/provider" {
  capabilities = ["create", "update"]
}

# Set custom_metadata.register_id without access to values or customer lists.
path "secret/metadata/customers/+/provider" {
  capabilities = ["update"]
}
