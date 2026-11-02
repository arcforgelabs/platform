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
pid=""
cleanup() {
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
grep -qx 'root token revoked; staff and Arc sign-in set up' "$work/setup.log" || { fail=$((fail + 1)); say "FAIL  setup log"; }
unset recovery
if GATEWAY_TOKEN="$gateway_token" python3 "$REPO/scripts/openbao/test-staff.py" "$work"; then
  pass=$((pass + 1))
else
  fail=$((fail + 1))
fi

say "$pass passed, $fail failed ($(bao version | head -n 1))"
[ "$fail" = 0 ]
