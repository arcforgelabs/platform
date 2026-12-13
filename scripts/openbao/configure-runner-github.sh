#!/usr/bin/env bash
# Install only the fixed GitHub Actions JWT mount. No role or token is issued.
set +x
. "$(dirname "$0")/lib.sh"
need_tools bao jq

mount=jwt-runner-canary-github
description='Arc Forge runner canary GitHub job identity'
issuer=https://token.actions.githubusercontent.com
config="$REPO/scripts/runner-canary/openbao/github-discovery.json"

jq -e --arg issuer "$issuer" '. == {
  oidc_discovery_url: $issuer, bound_issuer: $issuer, jwt_supported_algs: ["RS256"]
}' "$config" >/dev/null || die "GitHub JWT configuration does not match the reviewed boundary"
[ "$#:${1:-}" != 1:--check ] || exit 0
[ "$#" = 0 ] || die "unexpected GitHub JWT setup argument"

entry=$(bao auth list -format=json | jq -ce --arg path "$mount/" '.[ $path ] // {}')
if [ "$entry" = '{}' ]; then
  bao auth enable -path="$mount" -description="$description" jwt >/dev/null
  bao write "auth/$mount/config" "@$config" >/dev/null
else
  jq -e '.type == "jwt"' <<<"$entry" >/dev/null || die "existing mount has a different auth type"
fi

bao read -format=json "auth/$mount/config" | jq -e --arg issuer "$issuer" '.data |
  .oidc_discovery_url == $issuer and .bound_issuer == $issuer and
  .jwt_supported_algs == ["RS256"] and (.default_role // "") == "" and
  (.oidc_client_id // "") == "" and (.jwks_url // "") == "" and
  (.oidc_discovery_ca_pem // "") == "" and (.jwks_ca_pem // "") == "" and
  ((.jwks_pairs // []) | length) == 0 and
  ((.jwt_validation_pubkeys // []) | length) == 0 and
  ((.provider_config // {}) | length) == 0 and
  (.skip_discovery_validation // false) == false
' >/dev/null || die "GitHub JWT config is missing or differs. Reconcile the mount before proceeding."
say "GitHub job JWT mount verified; no job role installed"
