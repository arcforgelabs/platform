#!/usr/bin/env bash
# One owner for staff auth, policies and control groups (arcforgelabs/platform#220).
# --check validates the public pins without a connection to OpenBao.
# shellcheck source-path=SCRIPTDIR source=lib.sh
# The staged setup below the replay hold is intentionally unreachable (#463).
# shellcheck disable=SC2317
. "$(dirname "$0")/lib.sh"
need_tools jq openssl
[ "$#" = 0 ] || { [ "$#" = 1 ] && [ "$1" = --check ]; } || die "use configure-staff.sh [--check]"
# Keep --check offline and preserve the explicit address for local tests.
if [ "${1:-}" != --check ]; then
  BAO_ADDR="${BAO_ADDR:-$(bao_addr "$OPENBAO_HOST")}"
  export BAO_ADDR
fi
pins="${OPENBAO_STAFF_JWT_FILE:-$REPO/scripts/openbao/staff-jwt.json}"
jq -e '
  (.bound_issuer | type == "string" and startswith("https://")) and
  .bound_audiences == ["openbao"] and .client_id == "openbao-cli" and
  (.public_keys | type == "object" and length > 0) and
  all(.public_keys[]; .public_key | type == "string" and length > 0)
' "$pins" >/dev/null || die "pin the ES256 public keys from openbao_jwt in $pins; see scripts/openbao/README.md"
# Keycloak exports base64 DER. Accept PEM too, for a local test or reviewed pins.
config="$(jq '{bound_issuer, jwt_supported_algs: ["ES256"], jwt_validation_pubkeys:
  [.public_keys[].public_key | if startswith("-----BEGIN PUBLIC KEY-----") then .
    else "-----BEGIN PUBLIC KEY-----\n" + . + "\n-----END PUBLIC KEY-----\n" end]}' "$pins")"
while IFS= read -r key; do
  details="$(printf '%s' "$key" | jq -r . | openssl pkey -pubin -text_pub -noout)" || die "bad public key in $pins"
  grep -q 'ASN1 OID: prime256v1' <<<"$details" || die "each pin must be an ES256 P-256 public key"
done < <(jq -c '.jwt_validation_pubkeys[]' <<<"$config")
# No OpenBao build has passed the one-use control-group gate. Block both
# --check (also called before init) and configuration before any server request.
# Remove this hold only with a pinned build that passes test-local.sh unchanged.
# https://github.com/arcforgelabs/platform/pull/463
die "staff approval is blocked: OpenBao 2.7.1 permits replay; resolve arcforgelabs/platform#463 and pass the one-use gate before setup"
[ "${1:-}" != --check ] || exit 0
need_tools bao

# Control groups are built into OpenBao 2.7.1. The policy stanza enables them.
for p in "$REPO"/scripts/openbao/policies/*.hcl; do
  bao policy write "$(basename "$p" .hcl)" "$p" >/dev/null
done
if ! bao secrets list -format=json | jq -e 'has("kv-admin/")' >/dev/null; then
  bao secrets enable -path=kv-admin -version=2 kv >/dev/null
fi
if ! bao auth list -format=json | jq -e 'has("jwt-staff/")' >/dev/null; then
  bao auth enable -path=jwt-staff jwt >/dev/null
fi
printf '%s' "$config" | bao write auth/jwt-staff/config - >/dev/null
bao write auth/jwt-staff/role/staff role_type=jwt bound_audiences=openbao \
  user_claim=sub groups_claim=groups token_policies=default \
  token_ttl=5m token_max_ttl=5m token_explicit_max_ttl=5m >/dev/null
accessor="$(bao auth list -format=json | jq -r '."jwt-staff/".accessor')"
for group in staff-write staff-approve; do
  if existing="$(bao read -format=json "identity/group/name/$group" 2>/dev/null)"; then
    id="$(jq -r '.data.id' <<<"$existing")"
    alias_id="$(jq -r '.data.alias.id // empty' <<<"$existing")"
    bao write "identity/group/id/$id" type=external policies="$group" >/dev/null
  else
    id="$(bao write -field=id identity/group name="$group" type=external policies="$group")"
    alias_id=""
  fi
  bao write "identity/group-alias${alias_id:+/id/$alias_id}" \
    name="$group" mount_accessor="$accessor" canonical_id="$id" >/dev/null
done
say "staff auth, group policies and control groups: configured"
