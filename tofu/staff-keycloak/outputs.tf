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
