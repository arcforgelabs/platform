#!/usr/bin/env bash
# Staff and Arc sign-in to OpenBao (platform#220, design #193). The one owner
# of auth/jwt-staff: its pinned public keys, its roles and the policies.
#
#   scripts/openbao/configure-staff.sh --check   pins only, offline
#   BAO_TOKEN=<root> scripts/openbao/configure-staff.sh
#
# Only a root token can change sign-in (platform-gateway.hcl denies it), so
# staff-setup.sh runs this with a root token it makes and revokes. Safe to run
# again: a key rotation is a reviewed change to staff-jwt.json and one more run.
#
# OpenBao never calls Keycloak: no OIDC discovery, no JWKS URL. If Keycloak is
# down, only new staff and Arc sign-ins stop.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_tools jq openssl
[ "$#" = 0 ] || { [ "$#" = 1 ] && [ "$1" = --check ]; } || die "use configure-staff.sh [--check]"

pins="${OPENBAO_STAFF_JWT_FILE:-$REPO/scripts/openbao/staff-jwt.json}"
jq -e '
  (.bound_issuer | type == "string" and startswith("https://")) and
  .bound_audiences == ["openbao"] and
  (.public_keys | type == "object" and length > 0) and
  all(.public_keys[]; .public_key | type == "string" and length > 0)
' "$pins" >/dev/null || die "$pins needs bound_issuer, bound_audiences [\"openbao\"] and at least one ES256 public key"
# Keycloak gives base64 DER; OpenBao wants PEM.
config="$(jq '{bound_issuer, jwt_supported_algs: ["ES256"], jwt_validation_pubkeys:
  [.public_keys[].public_key | "-----BEGIN PUBLIC KEY-----\n" + . + "\n-----END PUBLIC KEY-----\n"]}' "$pins")"
while IFS= read -r key; do
  details="$(jq -r . <<<"$key" | openssl pkey -pubin -text_pub -noout 2>/dev/null)" || die "bad public key in $pins"
  grep -q 'ASN1 OID: prime256v1' <<<"$details" || die "each key in $pins must be an ES256 (P-256) public key"
done < <(jq -c '.jwt_validation_pubkeys[]' <<<"$config")
if [ "${1:-}" = --check ]; then
  say "pins: $(jq '.public_keys | length' "$pins") ES256 key(s) for $(jq -r .bound_issuer "$pins")"
  exit 0
fi

need_tools bao
[ -n "${BAO_TOKEN:-}" ] || die "needs a root token in BAO_TOKEN; run staff-setup.sh"

for p in "$REPO"/scripts/openbao/policies/*.hcl; do
  bao policy write "$(basename "$p" .hcl)" "$p" >/dev/null
done
if ! bao auth list -format=json | jq -e 'has("jwt-staff/")' >/dev/null; then
  bao auth enable -path=jwt-staff jwt >/dev/null
fi
printf '%s' "$config" | bao write auth/jwt-staff/config - >/dev/null
# Vendor parent keys (platform#244): a read needs a staff approval (the
# control group in platform-gateway.hcl).
if ! bao secrets list -format=json | jq -e 'has("kv-admin/")' >/dev/null; then
  bao secrets enable -path=kv-admin -version=2 kv >/dev/null
fi

# Tokens live 15 minutes and cannot be renewed past that.
ttl='{"token_ttl": "15m", "token_max_ttl": "15m", "token_explicit_max_ttl": "15m"}'
# A person in Keycloak group staff-write or staff-approve, signed in through
# openbao-cli. Each group is an OpenBao external group of the same name, which
# gives the policy of that name.
jq -n --argjson ttl "$ttl" '$ttl + {
  role_type: "jwt", bound_audiences: ["openbao"], user_claim: "sub", groups_claim: "groups",
  bound_claims: {azp: "openbao-cli", groups: ["staff-write", "staff-approve"]}
}' | bao write auth/jwt-staff/role/staff - >/dev/null
accessor="$(bao auth list -format=json | jq -r '."jwt-staff/".accessor')"
for group in staff-write staff-approve; do
  if existing="$(bao read -format=json "identity/group/name/$group" 2>/dev/null)"; then
    id="$(jq -r .data.id <<<"$existing")"
    alias_id="$(jq -r '.data.alias.id // empty' <<<"$existing")"
    bao write "identity/group/id/$id" type=external policies="$group" >/dev/null
  else
    id="$(bao write -field=id identity/group name="$group" type=external policies="$group")"
    alias_id=""
  fi
  bao write "identity/group-alias${alias_id:+/id/$alias_id}" \
    name="$group" mount_accessor="$accessor" canonical_id="$id" >/dev/null
done
# Arc's job: the confidential client arc-openbao (client credentials).
jq -n --argjson ttl "$ttl" '$ttl + {
  role_type: "jwt", bound_audiences: ["openbao"], user_claim: "sub",
  bound_claims: {azp: "arc-openbao"}, token_policies: ["arc-read"]
}' | bao write auth/jwt-staff/role/arc - >/dev/null
say "auth/jwt-staff: roles $(bao list -format=json auth/jwt-staff/role | jq -r 'join(" ")'); policies $(bao policy list | tr '\n' ' ')"
