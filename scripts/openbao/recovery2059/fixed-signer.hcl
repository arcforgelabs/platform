# INERT SOURCE ONLY. Outside configure-staff.sh's policies/*.hcl glob.
# Named policy: recovery2059-fixed-signer. No helper activates this policy.
path "auth/token/lookup-self" {
  capabilities = ["read"]
}
path "sys/policies/acl/recovery2059-fixed-signer" {
  capabilities = ["read"]
}
path "pki-machines/roles/recovery2059-stack-write" {
  capabilities = ["read"]
}
path "pki-machines/sign/recovery2059-stack-write" {
  capabilities = ["update"]
  required_parameters = ["csr", "common_name", "not_after", "exclude_cn_from_sans"]
  allowed_parameters = {
    "csr" = []
    "common_name" = ["recovery2059-stack-write"]
    "not_after" = []
    "exclude_cn_from_sans" = [true]
  }
}
# Native PKI revoke accepts a serial, not a role-scoped issuance handle.
# The root-owned helper restricts this grant to its single saved certificate.
path "pki-machines/revoke" {
  capabilities = ["update"]
  required_parameters = ["serial_number"]
  allowed_parameters = {
    "serial_number" = []
  }
}
# Only exact known serials are read by the helper. No list permission.
path "pki-machines/cert/*" {
  capabilities = ["read"]
}
