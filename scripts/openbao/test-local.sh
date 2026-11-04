#!/usr/bin/env bash
# Local test of the OpenBao policies and the snapshot format. Runs on any
# machine with bao, openssl and jq; loopback only, nothing is kept.
#
#   scripts/openbao/test-local.sh
#
# It starts a throwaway one-node OpenBao with Raft storage and a static seal
# key made for this run, initialises it, applies policies/*.hcl and the cert
# role for a throwaway gateway certificate, then checks what the gateway's
# token may and may not do, and that a snapshot passes check_snapshot.
# Every key, token and file is deleted on exit.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_tools bao openssl jq tar python3 curl

work="$(mktemp -d)"
pid="" agent_pid=""
cleanup() {
  [ -z "$agent_pid" ] || kill "$agent_pid" 2>/dev/null || true
  [ -n "$pid" ] && kill -INT "$pid" 2>/dev/null && wait "$pid" 2>/dev/null
  rm -rf "$work"
}
trap cleanup EXIT

port=$((20000 + RANDOM % 20000))
mkcert() {
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 1 \
    -subj "/CN=$1" "${@:2}" -keyout "$work/$1.key" -out "$work/$1.crt" 2>/dev/null
}
mkcert localhost -addext "subjectAltName=IP:127.0.0.1"
mkcert gateway
openssl rand -out "$work/seal.key" 32
mkdir -p "$work/raft" "$work/log"
cat >"$work/bao.hcl" <<HCL
api_addr     = "https://127.0.0.1:$port"
cluster_addr = "https://127.0.0.1:$((port + 1))"
storage "raft" {
  path    = "$work/raft"
  node_id = "test"
}
listener "tcp" {
  address         = "127.0.0.1:$port"
  cluster_address = "127.0.0.1:$((port + 1))"
  tls_cert_file   = "$work/localhost.crt"
  tls_key_file    = "$work/localhost.key"
}
# As the openbao role: the recovery listener, loopback and plain HTTP.
listener "tcp" {
  address                                  = "127.0.0.1:$((port + 2))"
  tls_disable                              = true
  disable_unauthed_generate_root_endpoints = false
}
seal "static" {
  current_key_id = "test-1"
  current_key    = "file://$work/seal.key"
}
audit "file" "file" {
  options {
    file_path = "$work/log/audit.log"
  }
}
HCL
bao server -config="$work/bao.hcl" >"$work/server.log" 2>&1 &
pid=$!
export BAO_ADDR="https://127.0.0.1:$port" BAO_CACERT="$work/localhost.crt"
for _ in $(seq 20); do bao status >/dev/null 2>&1 && break; [ $? = 2 ] && break; sleep 0.5; done
[ "$(bao_state)" = uninitialised ] || die "test server did not start; see $work/server.log"

init="$(bao operator init -recovery-shares=1 -recovery-threshold=1 -format=json)"
BAO_TOKEN="$(jq -r .root_token <<<"$init")"
recovery="$(jq -r '.recovery_keys_b64[0]' <<<"$init")"
unset init
export BAO_TOKEN
wait_unsealed || die "test server did not unseal"
test_root_token="$BAO_TOKEN"
for p in "$REPO"/scripts/openbao/policies/*.hcl; do
  bao policy write "$(basename "$p" .hcl)" "$p" >/dev/null
done
bao auth enable -path=cert cert >/dev/null
bao secrets enable -path=secret -version=2 kv >/dev/null
bao write auth/cert/certs/prod-forge-gateway certificate=@"$work/gateway.crt" \
  token_policies=platform-gateway >/dev/null
GATEWAY_CERT="$work/gateway.crt" GATEWAY_KEY="$work/gateway.key"
BAO_TOKEN="$(BAO_TOKEN='' gateway_login)"
export BAO_TOKEN

pass=0 fail=0
check() { # check allowed|denied <description> <command...>
  local want="$1" what="$2" out rc=0
  shift 2
  out="$("$@" 2>&1)" || rc=$?
  if [ "$want" = allowed ] && [ "$rc" = 0 ]; then
    pass=$((pass + 1)); say "ok    allowed: $what"
  elif [ "$want" = denied ] && [ "$rc" != 0 ] && grep -q 'permission denied' <<<"$out"; then
    pass=$((pass + 1)); say "ok    denied:  $what"
  else
    fail=$((fail + 1)); say "FAIL  want $want: $what (exit $rc)"
  fi
}

check allowed "write and read secret/gate/test" bao kv put -mount=secret gate/test result=ok
check allowed "read secret/gate/test" bao kv get -mount=secret gate/test
check denied "read the canary under secret/break-glass/" bao kv get -mount=secret break-glass/canary
check denied "list the canary folder" bao kv list -mount=secret break-glass/
check allowed "mount its own engine svc-test/" bao secrets enable -path=svc-test kv
check allowed "tune its own engine svc-test/" bao secrets tune -default-lease-ttl=1h svc-test/
check allowed "write policy svc-app" bao policy write svc-app - <<<'path "svc-test/*" { capabilities = ["read"] }'
check allowed "save a Raft snapshot" bao operator raft snapshot save "$work/test.snap"
check denied "tune secret/ to log a response key in clear text" \
  bao secrets tune -audit-non-hmac-response-keys=value secret/
check denied "tune secret/ through sys/mounts/secret/tune" \
  bao write sys/mounts/secret/tune audit_non_hmac_request_keys=value
check denied "disable secret/" bao secrets disable secret/
check denied "tune auth cert/ through sys/mounts/auth/cert/tune" \
  bao write sys/mounts/auth/cert/tune audit_non_hmac_request_keys=certificate
check denied "tune auth cert/ through sys/auth/cert/tune" \
  bao auth tune -audit-non-hmac-request-keys=certificate cert/
check denied "enable a new auth method" bao auth enable userpass
check denied "add a cert role" bao write auth/cert/certs/extra certificate=@"$work/gateway.crt" token_policies=platform-gateway
check denied "change its own policy" bao policy write platform-gateway - <<<'path "*" { capabilities = ["sudo"] }'
check denied "change the default policy" bao policy write default - <<<'path "*" { capabilities = ["sudo"] }'
check denied "restore a snapshot" bao operator raft snapshot restore "$work/test.snap"
check denied "read raw storage" bao read sys/raw/core/keyring

# The new job policies stay separate from the broad gateway policy.
# Use real local requests and synthetic values (arcforgelabs/platform#221).
gateway_token="$BAO_TOKEN"
declare -A job_tokens
for policy in customers-apply openclaw-gateway runner-plan-read; do
  job_tokens[$policy]="$(BAO_TOKEN="$test_root_token" bao token create \
    -policy="$policy" -no-default-policy -ttl=5m -format=json | jq -er .auth.client_token)"
done
BAO_TOKEN="$test_root_token" bao secrets enable -path=kv-admin -version=2 kv >/dev/null
BAO_TOKEN="$test_root_token" bao write kv-admin/data/linode/parent - \
  <<<'{"data":{"token":"synthetic-parent"}}' >/dev/null
for vendor in linode cloudflare tailscale; do
  BAO_TOKEN="$test_root_token" bao write "secret/data/runner/plan/customers/$vendor" - \
    <<<'{"data":{"token":"synthetic-plan"}}' >/dev/null
done
BAO_TOKEN="$test_root_token" bao write secret/data/runner/apply/customers/linode - \
  <<<'{"data":{"token":"synthetic-apply"}}' >/dev/null
BAO_TOKEN="$test_root_token" bao write secret/data/customers/example-b/provider - \
  <<<'{"data":{"tunnel_token":"synthetic-other"}}' >/dev/null

BAO_TOKEN="$gateway_token"
check allowed "trusted gateway sets the register reference before apply" \
  bao kv metadata put -mount=secret -custom-metadata=register_id=customer-example-a-provider customers/example-a/provider

BAO_TOKEN="${job_tokens[customers-apply]}"
check allowed "customers apply creates provider values" bao write secret/data/customers/example-a/provider - \
  <<<'{"data":{"tunnel_token":"synthetic-first","r2_access_key_id":"synthetic-id","r2_secret_access_key":"synthetic-key"}}'
check allowed "customers apply replaces provider values" bao write secret/data/customers/example-a/provider - \
  <<<'{"data":{"tunnel_token":"synthetic-rotated","r2_access_key_id":"synthetic-id","r2_secret_access_key":"synthetic-key"}}'
check denied "customers apply changes the register reference" \
  bao kv metadata put -mount=secret -custom-metadata=register_id=customer-example-a-provider customers/example-a/provider
# Metadata update also controls retention. Reject it before another value write
# and prove that the earlier versions survive (platform#460, discussion_r4412953446).
check denied "customers apply reduces retained versions" \
  bao kv metadata put -mount=secret -max-versions=1 customers/example-a/provider
check denied "customers apply schedules version deletion" \
  bao kv metadata put -mount=secret -delete-version-after=24h customers/example-a/provider
check denied "customers apply deletes all provider metadata and versions" \
  bao kv metadata delete -mount=secret customers/example-a/provider
check denied "customers apply deletes an old provider version" \
  bao kv delete -mount=secret -versions=1 customers/example-a/provider
check denied "customers apply destroys an old provider version" \
  bao kv destroy -mount=secret -versions=1 customers/example-a/provider
check allowed "customers apply writes after rejected retention changes" bao write secret/data/customers/example-a/provider - \
  <<<'{"data":{"tunnel_token":"synthetic-rotated","r2_access_key_id":"synthetic-id","r2_secret_access_key":"synthetic-key"}}'
check denied "customers apply reads its own provider values" bao read secret/data/customers/example-a/provider
check denied "customers apply reads another customer's values" bao read secret/data/customers/example-b/provider
check denied "customers apply reads metadata" bao read secret/metadata/customers/example-a/provider
check denied "customers apply lists customers" bao list secret/metadata/customers
check denied "customers apply deletes provider values" bao delete secret/data/customers/example-a/provider
check denied "customers apply writes outside a provider path" bao write secret/data/customers/example-a/other - \
  <<<'{"data":{"token":"synthetic"}}'
check denied "customers apply writes a nested customer path" bao write secret/data/customers/example-a/nested/provider - \
  <<<'{"data":{"token":"synthetic"}}'

BAO_TOKEN="${job_tokens[openclaw-gateway]}"
provider_values_match() {
  bao read -format=json secret/data/customers/example-a/provider | jq -e \
    '.data.data == {tunnel_token: "synthetic-rotated", r2_access_key_id: "synthetic-id", r2_secret_access_key: "synthetic-key"}' >/dev/null
}
check allowed "deploy reader gets the rotated provider values" provider_values_match
check denied "deploy reader writes provider values" bao write secret/data/customers/example-a/provider - \
  <<<'{"data":{"token":"synthetic"}}'
check denied "deploy reader lists customers" bao list secret/metadata/customers
check denied "deploy reader reads a runner key" bao read secret/data/runner/plan/customers/linode

BAO_TOKEN="${job_tokens[runner-plan-read]}"
for vendor in linode cloudflare tailscale; do
  check allowed "runner reads the customers $vendor plan key" bao read "secret/data/runner/plan/customers/$vendor"
done
check denied "runner writes a plan key" bao write secret/data/runner/plan/customers/linode - \
  <<<'{"data":{"token":"synthetic"}}'
check denied "runner reads an apply key" bao read secret/data/runner/apply/customers/linode
check denied "runner reads customer provider values" bao read secret/data/customers/example-a/provider
check denied "runner reads a vendor parent" bao read kv-admin/data/linode/parent
check denied "runner lists plan keys" bao list secret/metadata/runner/plan

BAO_TOKEN="$gateway_token"
provider_history_matches() {
  bao read -format=json secret/metadata/customers/example-a/provider | jq -e '
    .data | .max_versions == 0 and .delete_version_after == "0s" and
    .custom_metadata.register_id == "customer-example-a-provider" and
    .current_version == 3 and (.versions | keys == ["1", "2", "3"]) and
    all(.versions[]; .destroyed == false and .deletion_time == "")' >/dev/null
}
check allowed "trusted gateway confirms retention and all three versions remain" provider_history_matches
provider_first_version_matches() {
  bao kv get -mount=secret -version=1 -format=json customers/example-a/provider | jq -e \
    '.data.data == {tunnel_token: "synthetic-first", r2_access_key_id: "synthetic-id", r2_secret_access_key: "synthetic-key"}' >/dev/null
}
check allowed "trusted gateway reads the first version after the next write" provider_first_version_matches
check allowed "existing gateway reads customer provider values" provider_values_match
check denied "existing gateway reads a vendor parent" bao read kv-admin/data/linode/parent
unset test_root_token job_tokens gateway_token

if (check_snapshot "$work/test.snap"); then
  pass=$((pass + 1)); say "ok    snapshot header: gzip tar with meta.json, state.bin, SHA256SUMS"
else
  fail=$((fail + 1)); say "FAIL  snapshot header"
fi
printf 'not a snapshot' >"$work/bad.snap"
if (check_snapshot "$work/bad.snap") 2>/dev/null; then
  fail=$((fail + 1)); say "FAIL  a non-snapshot file passed check_snapshot"
else
  pass=$((pass + 1)); say "ok    a non-snapshot file fails check_snapshot"
fi

# Staff and Arc sign-in (platform#220): staff-setup.sh gets the recovery key
# on stdin, as `platform-openbao staff` does, with synthetic ES256 pins.
for k in staff other; do
  openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out "$work/$k.key" 2>/dev/null
done
export OPENBAO_STAFF_JWT_FILE="$work/staff-jwt.json"
jq -n --arg key "$(openssl pkey -in "$work/staff.key" -pubout -outform DER | base64 -w0)" '{
  bound_issuer: "https://staff.example/realms/staff", bound_audiences: ["openbao"],
  public_keys: {test: {public_key: $key}}}' >"$OPENBAO_STAFF_JWT_FILE"
gateway_token="$BAO_TOKEN"
export OPENBAO_RECOVERY_ADDR="http://127.0.0.1:$((port + 2))" OPENBAO_RECOVERY_SSH=''
setup() { BAO_TOKEN='' "$REPO/scripts/openbao/staff-setup.sh"; }
not_open() { curl -sS "$OPENBAO_RECOVERY_ADDR/v1/sys/generate-root/attempt" | jq -e '.started == false' >/dev/null; }
result() { # result <description> <command...>
  local what="$1"
  shift
  if "$@"; then pass=$((pass + 1)); say "ok    $what"; else fail=$((fail + 1)); say "FAIL  $what"; fi
}
bad_input() { ! printf 'not a key\n' | setup >/dev/null 2>&1; }
wrong_key() { ! openssl rand -base64 32 | setup >/dev/null 2>&1 && not_open; }
right_key() { printf '%s\n' "$recovery" | setup >>"$work/setup.log" 2>&1 && not_open; }
result "staff setup refuses stdin that is not a key" bad_input
result "staff setup with a wrong recovery key fails and cancels the generation" wrong_key
result "staff setup with the recovery key" right_key
result "staff setup a second time (key rotation run)" right_key
grep -qx 'root token revoked; staff and machine sign-in set up' "$work/setup.log" || { fail=$((fail + 1)); say "FAIL  setup log"; }
unset recovery
if GATEWAY_TOKEN="$gateway_token" GATEWAY_CERT="$GATEWAY_CERT" GATEWAY_KEY="$GATEWAY_KEY" \
  python3 "$REPO/scripts/openbao/test-staff.py" "$work"; then
  pass=$((pass + 1))
else
  fail=$((fail + 1))
fi

# Machine sign-in (platform#220): the gateway issues Arc's first certificate,
# then the stock Agent, with the role's own settings file, signs in, keeps a
# token file and renews the certificate.
machine=prod-arc-haven
export BAO_TOKEN="$gateway_token"
check allowed "issue a machine's first certificate" \
  bash -c "bao write -format=json pki-machines/issue/$machine common_name=$machine ttl=40s >'$work/issued.json'"
check denied "change the machine CA" bao write pki-machines/roles/extra allowed_domains=extra
mkdir -m 0700 "$work/agent"
jq -r '.data.certificate, .data.private_key' "$work/issued.json" >"$work/agent/machine.pem"
pem="$work/agent/machine.pem"
first_serial="$(openssl x509 -in "$pem" -noout -serial)"
pair() { openssl x509 -in "$pem" -noout -pubkey | cmp -s - <(openssl pkey -in "$pem" -pubout); }
python3 "$REPO/scripts/openbao/render-agent.py" "$REPO/ansible/roles/openbao-agent" "$work/agent/agent.hcl" \
  openbao_agent_name="$machine" openbao_agent_addr="$BAO_ADDR" openbao_agent_dir="$work/agent" \
  openbao_agent_token_file="$work/agent/token" openbao_agent_cert_ttl=40s openbao_agent_ca_cert="$BAO_CACERT" \
  "openbao_agent_env_files:=[{\"path\": \"$work/agent/app.env\", \"entries\": [
    {\"env\": \"A2A_CLAUDE_TOKEN\", \"secret\": \"arc/a2a\", \"field\": \"claude_peer_token\"},
    {\"env\": \"CRABBOX_COORDINATOR\", \"secret\": \"arc/crabbox\", \"field\": \"CRABBOX_COORDINATOR\"}]}]"
sed -i "s|^pid_file = .*|pid_file = \"$work/agent/agent.pid\"|" "$work/agent/agent.hcl"
start_agent() {
  rm -f "$work/agent/token"
  BAO_TOKEN='' bao agent -config="$work/agent/agent.hcl" >>"$work/agent.log" 2>&1 &
  agent_pid=$!
  local _
  for _ in $(seq 30); do [ -s "$work/agent/token" ] && break; sleep 1; done
}
stop_agent() { kill "$agent_pid" 2>/dev/null; wait "$agent_pid" 2>/dev/null || true; agent_pid=""; }
bao kv put -mount=secret arc/a2a claude_peer_token=synthetic-peer >/dev/null
bao kv put -mount=secret arc/crabbox CRABBOX_COORDINATOR=https://coordinator.invalid >/dev/null
start_agent
agent_token() { BAO_TOKEN="$(cat "$work/agent/token")" "$@"; }
policies() { agent_token bao token lookup -format=json | jq -e '.data.policies == ["arc-read", "default"]' >/dev/null; }
result "Agent: signs in with the certificate and writes the token file" policies
# Apps that take keys from the environment (A2A, Crabbox): one file, mode 0640.
env_file() {
  for _ in $(seq 15); do [ -s "$work/agent/app.env" ] && break; sleep 1; done
  [ "$(stat -c %a "$work/agent/app.env")" = 640 ] &&
    [ "$(cat "$work/agent/app.env")" = "$(printf 'A2A_CLAUDE_TOKEN=synthetic-peer\nCRABBOX_COORDINATOR=https://coordinator.invalid')" ]
}
result "Agent: writes the environment file from Arc's keys" env_file
bao kv put -mount=secret arc/flow-cloudflare value=synthetic >/dev/null
check allowed "Arc: read its own key" agent_token bao kv get -mount=secret arc/flow-cloudflare
check denied "Arc: read outside secret/arc/" agent_token bao kv get -mount=secret gate/test
check denied "Arc: read the Claude link hand-off" agent_token bao kv get -mount=secret handoff/claude-link
check denied "Arc: write its keys" agent_token bao kv put -mount=secret arc/flow-cloudflare value=x
check denied "Arc: issue a certificate for another machine" \
  agent_token bao write pki-machines/issue/prod-forge-gateway common_name=prod-forge-gateway
other_name() { ! agent_token bao write pki-machines/issue/$machine common_name=prod-forge-gateway >/dev/null 2>&1; }
result "Arc: its pki role refuses another name" other_name
mkcert "$machine"
self_signed() { ! bao login -method=cert -token-only -client-cert="$work/$machine.crt" -client-key="$work/$machine.key" name=$machine >/dev/null 2>&1; }
result "a self-signed certificate with Arc's name cannot sign in" self_signed
renewed() {
  local _
  for _ in $(seq 60); do
    [ "$(openssl x509 -in "$pem" -noout -serial)" != "$first_serial" ] && break
    sleep 1
  done
  [ "$(openssl x509 -in "$pem" -noout -serial)" != "$first_serial" ] && pair
}
result "Agent: renews the certificate before it ends, with the matching key" renewed
# A restart while the certificate is still valid: pkiCert reads the pair back
# from its file, and must keep the key (#581).
restart_valid() { stop_agent; start_agent; pair && policies; }
result "Agent: a restart while the certificate is valid keeps its key" restart_valid
sleep 45 # the first certificate has ended; a new sign-in must use the new one
relogin() { stop_agent; start_agent; policies; }
result "Agent: after a restart, signs in with the renewed certificate" relogin
stop_agent

say "$pass passed, $fail failed ($(bao version | head -n 1))"
[ "$fail" = 0 ]
