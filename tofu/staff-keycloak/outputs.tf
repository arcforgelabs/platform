output "saml_metadata_url" {
  description = "Realm staff SAML descriptor: Linode's IDP configuration is made from it."
  value       = "https://${var.fqdn}:8443/realms/staff/protocol/saml/descriptor"
}

output "saml_entity_id" {
  description = "Issuer of the assertions: saml.entity_id at Linode."
  value       = "https://${var.fqdn}:8443/realms/staff"
}

output "saml_sso_url" {
  description = "saml.idp_url at Linode."
  value       = "https://${var.fqdn}:8443/realms/staff/protocol/saml"
}

output "saml_signing_certificates" {
  description = "Public certificates of the RS256 keys, by key id, with status and priority. Linode must hold a key's certificate before that key has the highest priority."
  value = {
    for k in data.keycloak_realm_keys.staff_rsa.keys :
    k.kid => { status = k.status, priority = k.provider_priority, certificate = k.certificate }
  }
}

output "openbao_jwt" {
  description = "What auth/jwt-staff pins: bound_issuer, bound_audiences, and the ES256 public keys by key id. Pin a new key before it has the highest priority."
  value = {
    bound_issuer    = "https://${var.fqdn}:8443/realms/staff"
    bound_audiences = ["openbao"]
    client_id       = keycloak_openid_client.openbao_cli.client_id
    public_keys = {
      for k in data.keycloak_realm_keys.staff_es256.keys :
      k.kid => { status = k.status, priority = k.provider_priority, public_key = k.public_key }
    }
  }
}

output "fixed_git_repair_entitlement" {
  description = "Private staff holder for only the gateway's c235hc fixed Git repair. Not a root or customer role."
  value = {
    holder = keycloak_user.staff["samuel"].id
    action = "c235hc/git-repair"
    client = keycloak_openid_client.git_repair.client_id
  }
}
