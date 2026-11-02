# Arc (auth/jwt-staff role arc, Keycloak client arc-openbao): reads its own
# keys under secret/arc/ and nothing else (platform#220, #508). The gateway
# writes them there; Arc cannot write, list other paths or read the canary.
path "secret/data/arc/*" {
  capabilities = ["read"]
}
