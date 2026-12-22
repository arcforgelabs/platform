mock_provider "cloudflare" {}
mock_provider "keycloak" {}
variables {
  application_user_profile_json = file("tests/fixtures/keycloak-26.8.1-user-profile.json")
  state_passphrase              = "synthetic-state-passphrase-0000000000000000"
  mail_token                    = "synthetic-mail-token"
}
run "staff_connection" {
  command = plan
  plan_options { target = [cloudflare_zero_trust_access_identity_provider.staff] }
  variables {
    staff_signing_certificate = "-----BEGIN CERTIFICATE-----\n${join("", [for i in range(10) : "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"])}\n-----END CERTIFICATE-----"
  }
  assert {
    condition = (
      cloudflare_zero_trust_access_identity_provider.staff[0].type == "saml" &&
      cloudflare_zero_trust_access_identity_provider.staff[0].config.force_authn &&
      cloudflare_zero_trust_access_identity_provider.staff[0].config.issuer_url == "https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff" &&
      cloudflare_zero_trust_access_identity_provider.staff[0].config.sso_target_url == "https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff/protocol/saml" &&
      one(cloudflare_zero_trust_access_identity_provider.staff[0].config.attributes) == "staff_username" &&
      one(cloudflare_zero_trust_access_identity_provider.staff[0].config.idp_public_certs) == var.staff_signing_certificate
    )
    error_message = "Require a Staff assertion with its public certificate and username."
  }
}
