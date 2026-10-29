# Runner jobs read plan keys only (arcforgelabs/platform#221).
# Each record holds one vendor key. Apply keys use a separate path.
path "secret/data/runner/plan/+/linode" {
  capabilities = ["read"]
}

path "secret/data/runner/plan/+/cloudflare" {
  capabilities = ["read"]
}

path "secret/data/runner/plan/customers/tailscale" {
  capabilities = ["read"]
}
