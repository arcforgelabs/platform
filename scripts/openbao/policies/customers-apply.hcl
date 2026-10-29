# The customers apply writes provider values. It cannot read or list them.
# Use this policy alone, without platform-gateway (arcforgelabs/platform#221).
# The trusted gateway sets register metadata before apply, with a separate token.
# Metadata update also controls retention; this writer must not have it (platform#460).
path "secret/data/customers/+/provider" {
  capabilities = ["create", "update"]
}
