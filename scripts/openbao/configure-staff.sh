#!/usr/bin/env bash
# Staff and machine sign-in to OpenBao (design #193). The one
# owner of auth/jwt-staff (its pinned public keys and role), of the machine
# CA pki-machines/ with its cert roles, and of the policies.
#
#   scripts/openbao/configure-staff.sh --check   pins only, offline
#   BAO_TOKEN=<root> scripts/openbao/configure-staff.sh [--gateway-role-only]
#
# Only a root token can change sign-in (platform-gateway.hcl denies it), so
# staff-setup.sh runs this with a root token it makes and revokes. Safe to run
# again: a key rotation is a reviewed change to staff-jwt.json and one more run.
#
# OpenBao never calls Keycloak: no OIDC discovery, no JWKS URL. If Keycloak is
# down, only new staff sign-ins stop. Machines never use Keycloak.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_tools jq openssl
case "$#:${1:-}" in
  0:|1:--check|1:--console-3045-only|1:--gateway-role-only) ;;
  *) die "use configure-staff.sh [--check|--console-3045-only|--gateway-role-only]" ;;
esac

roboforge_state="$REPO/scripts/openbao/roboforge-withdrawn"
roboforge_enrollment="$REPO/hosts/prod-gw-c235hc-01/operator-enrollment.json"
if [ "${1:-}" != --check ]; then
  need_tools bao
  [ -n "${BAO_TOKEN:-}" ] || die "needs a root token in BAO_TOKEN; run staff-setup.sh"
  if [ "$#" = 0 ] && [ -e "$roboforge_state" ]; then
    [ "$(cat "$roboforge_state")" = prod-gw-c235hc-01 ] || die "invalid RoboForge withdrawal marker"
    bash "$REPO/scripts/openbao/withdraw-roboforge.sh" cutoff
    if ! bash "$REPO/scripts/openbao/withdraw-roboforge.sh" cleanup; then
      die "RoboForge cutoff complete; reconcile remaining tokens or leaves before retry"
    fi
  fi
fi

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

if [ "${1:-}" = --console-3045-only ]; then
  # Create once. Never repurpose an existing mount or overwrite its policies.
  [ "$pins" = "$REPO/scripts/openbao/staff-jwt.json" ] || die "use the reviewed Staff pins"
  jq -e '.bound_issuer == "https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff"' "$pins" >/dev/null ||
    die "Console Staff issuer differs"
  approval="$REPO/scripts/openbao/console-3045"
  bao auth list -format=json | jq -e 'type=="object" and has("jwt-console-3045/") == false' >/dev/null ||
    die "Console mount needs reconciliation"
  bao policy list -format=json | jq -e 'type=="array" and index("console-3045-auth")==null' >/dev/null ||
    die "Console policy needs reconciliation"
  bao auth enable -path=jwt-console-3045 jwt >/dev/null
  printf '%s' "$config" | bao write auth/jwt-console-3045/config - >/dev/null
  bao read -format=json auth/jwt-console-3045/config | jq -e --argjson expected "$config" '
    def normalized: map(gsub("\\s"; "")) | sort;
    .data | .bound_issuer == $expected.bound_issuer and .jwt_supported_algs == ["ES256"]
    and (.jwt_validation_pubkeys | normalized) == ($expected.jwt_validation_pubkeys | normalized)
    and .default_role == "" and .jwks_url == "" and .oidc_discovery_url == ""
  ' >/dev/null || die "Console issuer failed readback"
  bao policy write console-3045-auth "$approval/console-3045-auth.hcl" >/dev/null
  observed="$(bao policy read console-3045-auth)"
  [ "$observed" = "$(cat "$approval/console-3045-auth.hcl")" ] || die "Console policy differs"
  bao write auth/jwt-console-3045/role/console-3045 - <"$approval/role.json" >/dev/null
  bao list -format=json auth/jwt-console-3045/role | jq -e '.==["console-3045"]' >/dev/null ||
    die "Console role list differs"
  bao read -format=json auth/jwt-console-3045/role/console-3045 |
    jq -e --slurpfile role "$approval/role.json" '
      ($role[0] | .token_ttl=300 | .token_max_ttl=300 | .token_explicit_max_ttl=300) as $expected |
      .data as $actual | all($expected | keys[]; $actual[.] == $expected[.])
      and $actual.bound_claims_type == "string"
    ' >/dev/null || die "Console role differs"
  say "dedicated Console approval rule configured and verified"
  exit 0
fi

configure_gateway_role() {
  # The direct gateway role client has no aliases into staff or mint policies.
  local mounts mount_type
  mounts="$(bao auth list -format=json)"
  mount_type="$(jq -er '
    if type != "object" then error("invalid auth mount reply")
    elif has("jwt-gateway-role/") then
      if ."jwt-gateway-role/".type == "jwt" then "jwt" else error("wrong approval mount type") end
    else "absent"
    end' <<<"$mounts")" || die "cannot verify the dedicated approval mount"
  if [ "${1:-}" = --gateway-role-only ]; then
    local roles status=0
    if [ "$mount_type" = jwt ]; then
      roles="$(bao list -format=json auth/jwt-gateway-role/role)" || status=$?
      case "$status" in
        0) jq -e 'type == "array" and all(.[]; . == "gateway-role")' <<<"$roles" >/dev/null ||
             die "dedicated approval mount has another role" ;;
        2) jq -e 'type == "object" and length == 0' <<<"$roles" >/dev/null ||
             die "cannot verify the empty approval role list" ;;
        *) die "cannot inspect the dedicated approval role list" ;;
      esac
    fi
    bao policy write gateway-role-auth "$REPO/scripts/openbao/policies/gateway-role-auth.hcl" >/dev/null
  fi
  if [ "$mount_type" = absent ]; then
    bao auth enable -path=jwt-gateway-role jwt >/dev/null
  fi
  printf '%s' "$config" | bao write auth/jwt-gateway-role/config - >/dev/null
  jq -n '{role_type: "jwt", bound_audiences: ["openbao-gateway-role"], user_claim: "sub",
    bound_claims: {azp: "openbao-gateway-role", gateway_role_action: "prod-forge-gateway/role-run"},
    claim_mappings: {sub: "private_subject", gateway_role_holder: "configured_holder", gateway_role_action: "action"},
    token_policies: ["gateway-role-auth"], token_no_default_policy: true,
    token_ttl: "5m", token_max_ttl: "5m", token_explicit_max_ttl: "5m"
  }' | bao write auth/jwt-gateway-role/role/gateway-role - >/dev/null
}

if [ "${1:-}" = --gateway-role-only ]; then
  configure_gateway_role --gateway-role-only
  bao read -format=json auth/jwt-gateway-role/config | jq -e --argjson expected "$config" '
    def normalized: map(gsub("\\s"; "")) | sort;
    .data | .bound_issuer == $expected.bound_issuer and .jwt_supported_algs == $expected.jwt_supported_algs
    and (.jwt_validation_pubkeys | normalized) == ($expected.jwt_validation_pubkeys | normalized)
    and .default_role == "" and .jwks_url == "" and .oidc_discovery_url == ""
  ' >/dev/null || die "dedicated approval issuer failed readback"
  bao read -format=json auth/jwt-gateway-role/role/gateway-role | jq -e '
    .data | .role_type == "jwt" and .user_claim == "sub" and .bound_audiences == ["openbao-gateway-role"]
    and .claim_mappings == {sub: "private_subject", gateway_role_holder: "configured_holder", gateway_role_action: "action"}
    and .bound_claims == {azp: "openbao-gateway-role", gateway_role_action: "prod-forge-gateway/role-run"}
    and .token_policies == ["gateway-role-auth"] and .token_no_default_policy
    and .token_ttl == 300 and .token_max_ttl == 300 and .token_explicit_max_ttl == 300
  ' >/dev/null || die "dedicated approval rule failed readback"
  if [ "$(bao policy read gateway-role-auth)" != "$(cat "$REPO/scripts/openbao/policies/gateway-role-auth.hcl")" ]; then
    die "dedicated approval policy failed readback"
  fi
  say "dedicated gateway approval rule configured and verified"
  exit 0
fi

# The Staff preview has its own three-object enrollment. A general Staff
# setup must never install or update that identity.
roboforge_enabled=false
if [ ! -e "$roboforge_state" ] && [ -f "$roboforge_enrollment" ]; then
  roboforge_enabled=true
fi
for p in "$REPO"/scripts/openbao/policies/*.hcl; do
  if [ "$roboforge_enabled" = false ] && [ "$(basename "$p")" = roboforge-machine.hcl ]; then continue; fi
  bao policy write "$(basename "$p" .hcl)" "$p" >/dev/null
done
if ! bao auth list -format=json | jq -e 'has("jwt-staff/")' >/dev/null; then
  bao auth enable -path=jwt-staff jwt >/dev/null
fi
printf '%s' "$config" | bao write auth/jwt-staff/config - >/dev/null
# Vendor parent keys: a read needs a staff approval (the
# control group in platform-gateway.hcl).
if ! bao secrets list -format=json | jq -e 'has("kv-admin/")' >/dev/null; then
  bao secrets enable -path=kv-admin -version=2 kv >/dev/null
fi

# Stack credentials have their own KV v2 mount, never secret/ or kv-admin/.
if ! bao secrets list -format=json | jq -e 'has("kv-platform/")' >/dev/null; then
  bao secrets enable -path=kv-platform -version=2 kv >/dev/null
fi
# Every write to a stack path names the version it read (check-and-set), by
# the server's rule and not only by the scripts' habit.
bao write kv-platform/config cas_required=true >/dev/null

# A control-group read gates each direct console placement/migration batch.
# Nonsecret sentinel; it is never a credential supplied to a provider.
if ! bao kv get kv-admin/platform/stack-write >/dev/null 2>&1; then
  bao kv put kv-admin/platform/stack-write token=approved-stack-write >/dev/null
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
# A separate mount prevents a mint JWT inheriting jwt-staff external groups
# (including staff-write and staff-approve). Reuse the pinned
# ES256 public key; azp/aud/group must match this dedicated client.
if ! bao auth list -format=json | jq -e 'has("jwt-mint/")' >/dev/null; then
  bao auth enable -path=jwt-mint jwt >/dev/null
fi
printf '%s' "$config" | bao write auth/jwt-mint/config - >/dev/null
jq -n '{role_type: "jwt", bound_audiences: ["openbao-mint"], user_claim: "sub", groups_claim: "groups",
  bound_claims: {azp: "openbao-mint", groups: ["staff-approve"]},
  token_ttl: "5m", token_max_ttl: "5m", token_explicit_max_ttl: "5m", token_no_default_policy: true
}' | bao write auth/jwt-mint/role/mint-parent - >/dev/null
mint_accessor="$(bao auth list -format=json | jq -r '."jwt-mint/".accessor')"
if existing="$(bao read -format=json identity/group/name/mint-parent-approve 2>/dev/null)"; then
  mint_id="$(jq -r .data.id <<<"$existing")"
  mint_alias="$(jq -r '.data.alias.id // empty' <<<"$existing")"
  bao write "identity/group/id/$mint_id" type=external policies=mint-parent-approve >/dev/null
else
  mint_id="$(bao write -field=id identity/group name=mint-parent-approve type=external policies=mint-parent-approve)"
  mint_alias=""
fi
alias_path=identity/group-alias
if [ -n "$mint_alias" ]; then alias_path="$alias_path/id/$mint_alias"; fi
bao write "$alias_path" name=staff-approve mount_accessor="$mint_accessor" canonical_id="$mint_id" >/dev/null

# Action-only authentication. The signed configured holder comes directly from
# the private Keycloak owner, not email, a caller UUID or customer identity.
# No external groups, default policy, parent approval or secret read is inherited.
if ! bao auth list -format=json | jq -e 'has("jwt-git-repair/")' >/dev/null; then
  bao auth enable -path=jwt-git-repair jwt >/dev/null
fi
printf '%s' "$config" | bao write auth/jwt-git-repair/config - >/dev/null
jq -n '{role_type: "jwt", bound_audiences: ["openbao-git-repair"], user_claim: "sub",
  bound_claims: {azp: "openbao-git-repair", git_repair_action: "c235hc/git-repair"},
  claim_mappings: {sub: "private_subject", git_repair_holder: "configured_holder", git_repair_action: "action"},
  token_policies: ["git-repair-auth"], token_no_default_policy: true,
  token_ttl: "5m", token_max_ttl: "5m", token_explicit_max_ttl: "5m"
}' | bao write auth/jwt-git-repair/role/c235hc-git-repair - >/dev/null

configure_gateway_role

# Machine sign-in (Samuel 2 Nov 2026: people sign in with
# Keycloak, machines with certificates). pki-machines/ is a CA that never
# leaves OpenBao. Each machine gets a pki role that issues only its own name,
# and a cert role that maps that name to one policy. The gateway issues the
# first certificate (platform-gateway.hcl); the stock OpenBao Agent on the
# machine renews it with its own token (ansible/roles/openbao-agent).
# <machine name>:<policy>:<no default policy>. Keep Haven's existing grants;
# Aegis gets only its own renewal policy, not arc-read or default's cubbyhole.
# The gateway's stack-key reader (#756) gets only its own policy as well.
machines=(prod-arc-haven:arc-read:false prod-arc-maint-01:aegis-machine:true
  prod-forge-gateway-stacks:stack-key-reader:true)
if [ "$roboforge_enabled" = true ]; then
  machines+=(prod-gw-c235hc-01:roboforge-machine:true)
fi
if ! bao secrets list -format=json | jq -e 'has("pki-machines/")' >/dev/null; then
  bao secrets enable -path=pki-machines -max-lease-ttl=87600h pki >/dev/null
fi
if ! bao read -field=certificate pki-machines/cert/ca >/dev/null 2>&1; then
  bao write -field=certificate pki-machines/root/generate/internal common_name="Arc Forge OpenBao machines" \
    key_type=ec key_bits=256 ttl=87600h >/dev/null
fi
ca="$(bao read -field=certificate pki-machines/cert/ca)"
for entry in "${machines[@]}"; do
  IFS=: read -r name policy no_default_policy <<<"$entry"
  # Auth tokens have a hard one-hour cap, including rejected admission tokens
  # that lack revoke-self. Stock Agent reauthenticates when that cap is reached.
  # 30-day client certificates for this name only; the Agent renews early.
  bao write "pki-machines/roles/$name" allowed_domains="$name" allow_bare_domains=true \
    allow_subdomains=false allow_localhost=false allow_ip_sans=false enforce_hostnames=false \
    server_flag=false client_flag=true key_type=ec key_bits=256 ttl=720h max_ttl=720h >/dev/null
  printf '%s' "$ca" | jq -Rs --arg name "$name" --arg policy "$policy" \
    --argjson no_default_policy "$no_default_policy" '{
    display_name: $name, certificate: ., allowed_common_names: [$name], token_policies: [$policy],
    token_no_default_policy: $no_default_policy,
    token_ttl: "1h", token_max_ttl: "24h", token_explicit_max_ttl: "1h"}' | bao write "auth/cert/certs/$name" - >/dev/null
done
bash "$REPO/scripts/openbao/configure-operator-ssh.sh"
say "auth/jwt-staff roles: $(bao list -format=json auth/jwt-staff/role | jq -r 'join(" ")'); machines: ${machines[*]%%:*}; policies: $(bao policy list | tr '\n' ' ')"

# Explicit mode: normal staff setup must not require undeployed voters.
# Public certificates cross SSH; snapshot private keys stay on their hosts.
if [ "${OPENBAO_REGISTER_RAFT_CERTS:-0}" = 1 ]; then
  for host in prod-forge-openbao-2 prod-forge-openbao-3 prod-forge-openbao-4 prod-forge-openbao-5; do
    cert="$(ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -i /root/.ssh/openbao-deploy "root@$host" cat /etc/openbao/client/snapshot.crt)"
    printf '%s\n' "$cert" | openssl x509 -noout >/dev/null || die "invalid snapshot certificate from $host"
    printf '%s\n' "$cert" | jq -Rs --arg name "openbao-snapshot-$host" '{display_name: $name, certificate: ., token_policies: ["raft-snapshot"], token_ttl: "10m", token_max_ttl: "30m"}' | bao write "auth/cert/certs/openbao-snapshot-$host" \
      - >/dev/null
  done
fi
