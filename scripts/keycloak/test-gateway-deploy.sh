#!/usr/bin/env bash
# shellcheck disable=SC2015 # ok and bad never fail, so A && ok || bad is safe.
# Offline test for gateway-deploy.sh, with stand-ins for bao, platform-tofu,
# ansible-playbook and id. Runs on any machine with jq and openssl, as any
# user, in a throwaway folder deleted on exit.
#
#   scripts/keycloak/test-gateway-deploy.sh
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
deploy="$here/gateway-deploy.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
pass=0 fail=0
ok() { pass=$((pass + 1)); echo "PASS: $*"; }
bad() { fail=$((fail + 1)); echo "FAIL: $*"; }

mkdir -p "$work/bin" "$work/kv" "$work/run" "$work/log"
cat >"$work/bin/ssh" <<'B'
#!/usr/bin/env bash
printf '%s\n' "$*" >"$LOG/sure-ssh.argv"
cat >"$LOG/sure-ssh.stdin"
echo "Sure healthy on loopback"
B
# bao: a kv-v2 store in files. Logs every argv, so the test can check that
# no value ever reaches argv.
cat >"$work/bin/bao" <<'B'
#!/usr/bin/env bash
echo "$*" >>"$LOG/bao.argv"
kv="$KVDIR"
case "$1" in
  status) echo '{"initialized":true,"sealed":false}' ;;
  login) echo "s.test-token" ;;
  token) [ "$2 $3" = "revoke -self" ] && echo revoked >>"$LOG/revoked" ;;
  kv)
    shift; op="$1"; shift; mount="" fieldname="" cas=""
    while [ $# -gt 1 ]; do case "$1" in -mount=*) mount="${1#-mount=}" ;; -field=*) fieldname="${1#-field=}" ;; -cas=*) cas="${1#-cas=}" ;; -format=json) fmt=json ;; *) break ;; esac; shift; done
    path="$1"; shift; f="$kv/${path//\//_}"
    [ "$mount" = secret ] || { echo "wrong mount" >&2; exit 2; }
    case "$op" in
      get) if [ "$path" = keycloak-customer/management-client ] && [ -f "$LOG/fail-management-lookup" ]; then exit 2; fi; [ -f "$f" ] || exit 2; if [ -n "$fieldname" ]; then jq -r --arg k "$fieldname" '.[$k]' "$f"; elif [ "${fmt:-}" = json ]; then jq '{data: {data: ., metadata: {version: 7}}}' "$f"; else cat "$f"; fi ;;
      put)
        if [ "$cas" = 0 ] && [ -f "$f" ]; then echo "check-and-set failed" >&2; exit 2; fi
        if [ "$path" = keycloak-customer/tunnel ] && [ "$cas" != 0 ]; then
          [ "$cas" = 7 ] && [ ! -f "$LOG/deny-token-version" ] || exit 2
        fi
        obj='{}'
        if [ "$*" = - ]; then cat >"$f"; exit 0; fi
        for kvp in "$@"; do k="${kvp%%=*}"; v="${kvp#*=}"; [ "$v" = - ] && v="$(cat)"; obj="$(jq -c --arg k "$k" --arg v "$v" '.[$k]=$v' <<<"$obj")"; done
        echo "$obj" >"$f" ;;
    esac ;;
esac
B
cat >"$work/bin/platform-tofu" <<'T'
#!/usr/bin/env bash
echo "$* TF_VAR_management_client_secret=${TF_VAR_management_client_secret:+set}" >>"$LOG/tofu.argv"
echo "${TF_VAR_management_client_id:-unset} ${TF_VAR_management_auth_realm:-unset}" >"$LOG/realm-identity"
# apply runs in its own fetched tree, so it leaves no init in the caller's
# tree: a raw output after it needs its own init.
[ "$1" = apply ] && rm -f "$LOG/tofu-init-keycloak"
[ "$*" = "tofu tofu/keycloak init -input=false -lockfile=readonly" ] && : >"$LOG/tofu-init-keycloak"
if [ "$*" = "tofu tofu/keycloak output -raw management_client_secret" ]; then
  [ -f "$LOG/tofu-init-keycloak" ] || { echo "Error: Backend initialization required" >&2; exit 1; }
  printf management-SECRET
fi
[ "$*" = "output tofu/keycloak" ] && [ -f "$LOG/out-keycloak.json" ] && cat "$LOG/out-keycloak.json"
[ "$*" = "output tofu/keycloak-host" ] && [ -f "$LOG/out-host.json" ] && cat "$LOG/out-host.json"
# Like OpenTofu in a freshly fetched tree: no output before init.
[ "$*" = "tofu tofu/keycloak-host init -input=false -lockfile=readonly" ] && : >"$LOG/tofu-init"
if [ "$*" = "tofu tofu/keycloak-host output -json host_secrets" ]; then
  [ -f "$LOG/tofu-init" ] || { echo "Error: Backend initialization required" >&2; exit 1; }
  if [ -f "$LOG/saved-tunnel.json" ]; then
    cat "$LOG/saved-tunnel.json"
  else
    echo '{"tunnel_token":"tunnel-SECRET-1"}'
  fi
fi
[ "$1" = apply ] && [ -n "${TF_VAR_management_client_secret:-}" ] && echo "$TF_VAR_management_client_secret" >"$LOG/realm-secret"
[ "$1" = apply ] && [ -n "${TF_VAR_mail_token:-}" ] && echo "$TF_VAR_mail_token" >"$LOG/realm-mail"
exit 0
T
cat >"$work/bin/ansible-playbook" <<'A'
#!/usr/bin/env bash
echo "$*" >>"$LOG/ansible.argv"
f="${*: -1}"
if [[ "$f" = connector_token_source=* ]]; then
  f="${f#connector_token_source=}"
  stat -c %a "$f" >"$LOG/tunnel-file.mode"
  cp "$f" "$LOG/connector-token.copy"
  exit 0
fi
f="${f#keycloak_controller_secrets=}"
stat -c %a "$f" >"$LOG/hostjson.mode"; stat -c %a "$(dirname "$f")" >"$LOG/rundir.mode"
cp "$f" "$LOG/hostjson.copy"
A
# fetch-theme.py: writes a stand-in JAR root-only, or fails when told to.
cat >"$work/bin/fetch-theme" <<'F'
#!/usr/bin/env bash
echo "$*" >>"$LOG/fetch.argv"
[ -f "$LOG/fail-fetch" ] && exit 1
(umask 077; echo jar >"$2")
F
# HTTP fixtures at the gateway script's curl boundary.
cat >"$work/bin/curl" <<'C'
#!/usr/bin/env bash
printf '%s\n' "$*" >>"$LOG/curl.argv"
if [ -f "$LOG/master-realm.json" ]; then
  origin=https://prod-keycloak.tail652898.ts.net
  case "${*: -1}" in
    "$origin/realms/master/protocol/openid-connect/token")
      echo '{"access_token":"TOKEN-SECRET"}'; exit 0 ;;
    "$origin/admin/realms/master")
      if [[ " $* " == *" --request PUT "* ]]; then
        for arg in "$@"; do
          case "$arg" in
            @*/master-frontend.json) jq '. + {realm:"master"}' "${arg#@}" >"$LOG/master-realm.json" ;;
          esac
        done
      else
        cat "$LOG/master-realm.json"
      fi
      exit 0 ;;
    "$origin/realms/master/.well-known/openid-configuration")
      jq '{issuer: (.attributes.frontendUrl + "/realms/master")}' "$LOG/master-realm.json"; exit 0 ;;
  esac
fi
# With curl-ok: the durable client gets a token, reads arcforge, and master says 403.
if [ -f "$LOG/curl-ok" ]; then
  case "$*" in
    *"/realms/arcforge/protocol/openid-connect/token"*) echo '{"access_token":"TOKEN-SECRET"}'; exit 0 ;;
    *"/admin/realms/master"*) echo 403; exit 0 ;;
    *"/admin/realms/arcforge"*) echo '{"realm":"arcforge"}'; exit 0 ;;
  esac
fi
exit 97
C
printf '#!/bin/sh\necho 0\n' >"$work/bin/id"
chmod +x "$work/bin/"*
touch "$work/log/bao.argv"

# The commit platform-keycloak unpacked (the name of the tree's folder).
main_commit=1111111111111111111111111111111111111111
run() {
  env PATH="$work/bin:$PATH" LOG="$work/log" KVDIR="$work/kv" BAO_ADDR=https://openbao.test:8200 \
    PLATFORM_TOFU="$work/bin/platform-tofu" KEYCLOAK_FETCH_THEME="$work/bin/fetch-theme" KEYCLOAK_RUN_DIR="$work/run" KEYCLOAK_SECRETS_DIR="$work/secrets" \
    KEYCLOAK_COMMIT="${commit-$main_commit}" "$deploy" "$@" 2>&1
}

# 1. Bad step: refused before any sign-in.
if out="$(run nonsense)"; then bad "a bad step ran: $out"; else ok "a bad step is refused"; fi
[ -s "$work/log/bao.argv" ] && bad "bao ran for a bad step" || ok "no OpenBao call for a bad step"

# 2. keys without the minted R2 key: stores tunnel and admin client, then stops.
if out="$(run keys)"; then bad "keys passed with no R2 key: $out"; else ok "keys stops when the R2 key is missing"; fi
[ "$(jq -r .token "$work/kv/keycloak-customer_tunnel")" = tunnel-SECRET-1 ] && ok "tunnel token stored from the stack output" || bad "tunnel token not stored"
adm="$(jq -r .secret "$work/kv/keycloak-customer_admin-client")"
[ "${#adm}" = 64 ] && ok "admin client secret is 32 random bytes in hex" || bad "admin secret length ${#adm}"

# 3. A second keys run keeps both, never overwrites.
echo '{"r2_access_key_id":"AKID-SECRET","r2_secret_access_key":"SAK-SECRET"}' >"$work/kv/keycloak-customer_r2-backup"
out="$(run keys)" && ok "keys passes once the R2 key is there" || bad "keys failed: $out"
[ "$(jq -r .secret "$work/kv/keycloak-customer_admin-client")" = "$adm" ] && ok "admin client secret kept on a second run" || bad "admin secret changed"
grep -q -- "-cas=0" "$work/log/bao.argv" && ok "writes use check-and-set 0" || bad "no -cas=0"

# 4. playbook: host.json root-only while it runs, gone after, all four fields.
out="$(run playbook)" && ok "playbook step runs" || bad "playbook failed: $out"
[ "$(cat "$work/log/hostjson.mode")" = 600 ] && ok "host.json is 0600" || bad "host.json mode $(cat "$work/log/hostjson.mode")"
[ "$(cat "$work/log/rundir.mode")" = 700 ] && ok "its folder is 0700" || bad "folder mode $(cat "$work/log/rundir.mode")"
[ -z "$(ls -A "$work/run")" ] && ok "host.json and its folder are removed after" || bad "left in /run: $(ls -A "$work/run")"
grep -q -- "-e keycloak_theme_jar=$work/run/platform-keycloak\.[^/]*/theme\.jar -e keycloak_controller_secrets=" "$work/log/ansible.argv" && ok "the fetched theme JAR goes to the playbook" || bad "no theme JAR in: $(tail -1 "$work/log/ansible.argv")"
grep -q "ansible/roles/keycloak/defaults/main.yml" "$work/log/fetch.argv" && ok "the fetch reads the role's pin" || bad "fetch argv: $(cat "$work/log/fetch.argv")"
want='{"admin_client_secret":"'"$adm"'","r2_access_key_id":"AKID-SECRET","r2_secret_access_key":"SAK-SECRET","tunnel_token":"tunnel-SECRET-1"}'
[ "$(jq -cS . "$work/log/hostjson.copy")" = "$want" ] && ok "host.json holds the four fields, no stray newline" || bad "host.json: $(jq -cS . "$work/log/hostjson.copy")"
: >"$work/log/fail-fetch"; : >"$work/log/ansible.argv"
if out="$(run playbook)"; then bad "playbook ran with no theme JAR: $out"; else ok "a failed theme fetch stops the playbook step"; fi
[ -s "$work/log/ansible.argv" ] && bad "ansible ran after a failed fetch" || ok "no playbook run after a failed fetch"
[ -z "$(ls -A "$work/run")" ] && ok "nothing left in /run after a failed fetch" || bad "left in /run: $(ls -A "$work/run")"
rm "$work/log/fail-fetch"

# A previous prepare may have written valid files on the target hosts.
# A missing or invalid current OpenBao login must still prevent all cutover tasks.
if out="$(run postgres-cutover)"; then bad "cutover ran without its OpenBao login"; else ok "cutover refuses a missing login"; fi
printf '%s\n' '{"host":"fixture","username":"fixture"}' >"$work/kv/keycloak-customer_planetscale"
if out="$(run postgres-cutover)"; then bad "cutover ran with an incomplete OpenBao login"; else ok "cutover refuses an incomplete login"; fi
[ ! -s "$work/log/ansible.argv" ] && ok "neither invalid login reached Ansible" || bad "Ansible ran with an invalid login"
[ -z "$(ls -A "$work/run")" ] && ok "failed PlanetScale staging removed its temporary files" || bad "cutover left staging files"
rm "$work/kv/keycloak-customer_planetscale"

# Rotation delivery reads exactly one stored version, carries the token in
# a private file, and fails before the play on another tunnel or CAS refusal.
token_for() {
  printf '{"a":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","t":"%s","s":"%s"}' "$1" "$2" | base64 -w0
}
tunnel_id=aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee
old_secret="$(printf '%032d' 1 | base64 -w0)"
new_secret="$(printf '%032d' 2 | base64 -w0)"
old_token="$(token_for "$tunnel_id" "$old_secret")"
new_token="$(token_for "$tunnel_id" "$new_secret")"
token_slot="$work/kv/keycloak-customer_tunnel"
printf '{"token":"%s"}\n' "$old_token" >"$token_slot"
printf '{"tunnel_token":"%s"}\n' "$new_token" >"$work/log/saved-tunnel.json"
if out="$(run connector-token-check)"; then bad "check accepted different stored and saved tokens"; else ok "check refuses a custody mismatch"; fi
[ "$(jq -r .token "$token_slot")" = "$old_token" ] && ok "check keeps the existing token" || bad "check rewrote the vault"
touch "$work/log/deny-token-version"
: >"$work/log/ansible.argv"
if out="$(run connector-token-sync)"; then bad "sync ignored a version conflict"; else ok "sync stops on a version conflict"; fi
[ ! -s "$work/log/ansible.argv" ] && ok "connector unchanged after a vault conflict" || bad "connector touched after a vault conflict"
rm "$work/log/deny-token-version"
out="$(run connector-token-sync)" && ok "connector token sync passed" || bad "connector token sync failed: $out"
[ "$(jq -r .token "$token_slot")" = "$new_token" ] &&
  [ "$(cat "$work/log/connector-token.copy")" = "$new_token" ] &&
  [ "$(cat "$work/log/tunnel-file.mode")" = 600 ] &&
  grep -q -- 'kv put -mount=secret -cas=7 keycloak-customer/tunnel token=-' "$work/log/bao.argv" &&
  ! grep -Fq -- "$new_token" "$work/log/ansible.argv" "$work/log/bao.argv" &&
  ok "new token moves through the existing slot and a private file only" || bad "bad token handoff"
: >"$work/log/bao.argv"
out="$(run connector-token-sync)" && ! grep -q 'kv put ' "$work/log/bao.argv" &&
  ok "repeating the sync keeps the saved version" || bad "sync rewrote the same token"
out="$(run connector-token-check)" && grep -q 'connector_token_check=true' "$work/log/ansible.argv" &&
  ! grep -q 'kv put ' "$work/log/bao.argv" &&
  ok "healthy rehearsal uses the playbook check and makes no vault write" || bad "rehearsal is not read-only"
foreign_token="$(token_for 'aaaaaaaa-bbbb-cccc-dddd-111111111111' "$new_secret")"
printf '{"tunnel_token":"%s"}\n' "$foreign_token" >"$work/log/saved-tunnel.json"
: >"$work/log/ansible.argv"
if out="$(run connector-token-sync)"; then bad "sync accepted a different tunnel"; else ok "sync refuses a different tunnel"; fi
[ ! -s "$work/log/ansible.argv" ] && ok "connector untouched on identity mismatch" || bad "wrong token reached the play"
printf '{"token":"tunnel-SECRET-1"}\n' >"$token_slot"
rm "$work/log/saved-tunnel.json"

# 5. All other prerequisites exist: refusal must be the missing durable key.
echo '{"CLOUDFLARE_API_TOKEN":"MAIL-SECRET"}' >"$work/kv/keycloak-customer_mail"
if out="$(run realm)"; then bad "realm fell back to bootstrap"; else ok "realm refuses bootstrap fallback"; fi
[ -f "$work/log/realm-secret" ] && bad "apply ran without durable custody" || ok "no bootstrap apply through realm"
if out="$(run migrate-management)"; then bad "migration accepted failed validation"; else ok "migration fails on credential transport failure"; fi
[ "$(cat "$work/log/realm-identity")" = 'platform-tofu master' ] && ok "migration alone uses master bootstrap" || bad "wrong migration principal"
[ "$(jq -r .secret "$work/kv/keycloak-customer_management-client")" = management-SECRET ] && ok "durable secret handed to existing KV owner" || bad "durable custody missing"
[ "$(jq -r .secret "$work/kv/keycloak-customer_admin-client")" = "$adm" ] && ok "bootstrap recovery custody preserved" || bad "bootstrap custody changed"
if out="$(run retire-bootstrap </dev/null)"; then bad "retirement accepted failed validation"; else ok "retirement refuses failed durable validation"; fi
grep -q -- '--request PUT' "$work/log/curl.argv" && bad "retirement wrote before validation" || ok "no remote write after failed validation"
echo '{"realm":"master","oauth2DeviceCodeLifespan":350,"oauth2DevicePollingInterval":7,"attributes":{"frontendUrl":"https://accounts.arcforge.au","unrelated":"keep"}}' >"$work/log/master-realm.json"
: >"$work/log/curl.argv"
out="$(run master-frontend)" && ok "master frontend operation verifies the new issuer" || bad "master frontend failed: $out"
jq -e '.realm == "master" and .oauth2DeviceCodeLifespan == 350 and .oauth2DevicePollingInterval == 7 and .attributes == {
    frontendUrl:"https://prod-keycloak.tail652898.ts.net", unrelated:"keep"
  }' "$work/log/master-realm.json" >/dev/null && ok "master frontend preserves other settings" || bad "master realm settings changed unexpectedly"
out="$(run master-frontend)" && ok "master frontend can be verified again" || bad "repeated master frontend failed: $out"
[ "$(grep -c -- '--request PUT' "$work/log/curl.argv")" = 1 ] && ok "master frontend writes only on change" || bad "expected exactly one master PUT"
rm "$work/log/master-realm.json"
rm "$work/kv/keycloak-customer_mail" "$work/log/realm-secret"
# realm: stops without the mail token; then the client secret and the
# mail token go in the environment, not argv.
if out="$(run realm)"; then bad "realm ran with no mail token: $out"; else ok "realm stops when the mail token is missing"; fi
[ -f "$work/log/realm-secret" ] && bad "platform-tofu ran with no mail token" || ok "no apply without the mail token"
echo '{"CLOUDFLARE_API_TOKEN":"MAIL-SECRET"}' >"$work/kv/keycloak-customer_mail"
out="$(run realm)" && ok "realm step runs" || bad "realm failed: $out"
[ "$(cat "$work/log/realm-secret")" = management-SECRET ] && ok "platform-tofu apply gets the durable secret in its environment" || bad "secret not passed"
[ "$(cat "$work/log/realm-mail" 2>/dev/null)" = MAIL-SECRET ] && ok "platform-tofu apply gets TF_VAR_mail_token from OpenBao" || bad "mail token not passed"
# The apply names the commit of this tree (#1306 step 1b); with no commit it stops.
grep -q "^apply tofu/keycloak $main_commit " "$work/log/tofu.argv" && ok "platform-tofu apply names the tree's main commit" || bad "apply without the commit: $(grep '^apply' "$work/log/tofu.argv")"
grep -q '^apply tofu/keycloak TF_VAR' "$work/log/tofu.argv" && bad "an apply ran with no commit" || ok "no apply without a commit"
applies="$(grep -c '^apply ' "$work/log/tofu.argv")"
if out="$(commit='' run realm)"; then bad "realm ran from a tree with no commit name"; else ok "realm stops when the tree's folder is not a commit"; fi
[ "$(grep -c '^apply ' "$work/log/tofu.argv")" = "$applies" ] && ok "no apply from a tree with no commit name" || bad "an apply ran from an unnamed tree"

# mail-delivery: the mail token goes from OpenBao into both key files that
# the plan and apply routes read; every other line stays; no value printed.
mkdir -p "$work/secrets/plan" "$work/secrets/apply"
for m in plan apply; do
  printf 'CLOUDFLARE_API_TOKEN=cf-%s\nTF_VAR_mail_token=OLD-MAIL\nKEYCLOAK_CLIENT_ID=platform-tofu\nKEYCLOAK_CLIENT_SECRET=OLD-BOOTSTRAP\n' "$m" >"$work/secrets/$m/keycloak.env"
done
chmod 0600 "$work/secrets/plan/keycloak.env"; chmod 0644 "$work/secrets/apply/keycloak.env"
if out="$(run mail-delivery)"; then bad "delivery wrote to a file open to others: $out"; else ok "delivery refuses a key file that is not 0600"; fi
grep -q OLD-MAIL "$work/secrets/plan/keycloak.env" && ok "a refused delivery changes neither file" || bad "plan file changed before the check of both"
chmod 0600 "$work/secrets/apply/keycloak.env"
out="$(run mail-delivery)" && ok "mail-delivery runs" || bad "mail-delivery failed: $out"
for m in plan apply; do
  f="$work/secrets/$m/keycloak.env"
  [ "$(grep -c '^TF_VAR_mail_token=' "$f")" = 1 ] && grep -qx 'TF_VAR_mail_token=MAIL-SECRET' "$f" && ok "$m file holds the one current mail token" || bad "$m file: $(cut -d= -f1 "$f" | tr '\n' ' ')"
  grep -qx "CLOUDFLARE_API_TOKEN=cf-$m" "$f" && ok "$m file keeps its provider key" || bad "$m file lost a key"
  grep -qx 'TF_VAR_management_client_secret=management-SECRET' "$f" && grep -qx 'TF_VAR_management_client_id=platform-management' "$f" &&
    grep -qx 'TF_VAR_management_auth_realm=arcforge' "$f" && ok "$m file holds the durable management client" || bad "$m file: no management client"
  grep -q '^KEYCLOAK_CLIENT_' "$f" && bad "$m file keeps the legacy master client" || ok "$m file drops the legacy master client"
  [ "$(stat -c %a "$f")" = 600 ] && ok "$m file stays 0600" || bad "$m file mode $(stat -c %a "$f")"
done
grep -qE "MAIL-SECRET|management-SECRET" <<<"$out" && bad "mail-delivery printed a secret" || ok "mail-delivery prints names only"
grep -q 'delivered TF_VAR_management_auth_realm TF_VAR_management_client_id TF_VAR_management_client_secret TF_VAR_mail_token' <<<"$out" && ok "mail-delivery names what it delivered" || bad "no delivery receipt: $out"
mv "$work/kv/keycloak-customer_mail" "$work/kv/mail.aside"
if out="$(run mail-delivery)"; then bad "delivery ran with no mail token in OpenBao"; else ok "delivery stops when OpenBao has no mail token"; fi
mv "$work/kv/mail.aside" "$work/kv/keycloak-customer_mail"

[ "$(cat "$work/log/realm-identity")" = 'platform-management arcforge' ] && ok "normal realm uses only arcforge durable principal" || bad "wrong normal principal"
# console-handoff: the console's two admin keys from state outputs into
# OpenBao, once, check-and-set 0; same values kept; other values never
# overwritten; nothing written when an output is missing.
echo '{"sure_finance_activation":{"value":{"client_secret":"malformed","owner_subject":"not-a-subject"}}}' >"$work/log/out-keycloak.json"
if out="$(run sure-activate)"; then bad "Sure activation accepted malformed credentials"; else ok "Sure activation rejects malformed credentials"; fi
[ ! -e "$work/log/sure-ssh.argv" ] && ok "invalid state does not open SSH" || bad "Sure opened SSH for invalid state"
echo '{"sure_finance_activation":{"value":{"client_secret":"synthetic-only-secret","owner_subject":"12345678-1234-1234-1234-123456789012","owner_email":"sure-owner@example.invalid"}}}' >"$work/log/out-keycloak.json"
out="$(run sure-activate)" && ok "Sure activation reads its state output" || bad "Sure activation failed"
grep -Fxq -- '-T -o BatchMode=yes -o StrictHostKeyChecking=yes -o HostKeyAlias=sure-1 -o ConnectTimeout=10 root@sure-1 /usr/local/sbin/sure-activate' "$work/log/sure-ssh.argv" &&
  ok "Sure activation uses the fixed pinned host and remote command" || bad "Sure activation has the wrong SSH invocation"
printf '%s\n' synthetic-only-secret 12345678-1234-1234-1234-123456789012 sure-owner@example.invalid |
  cmp -s - "$work/log/sure-ssh.stdin" && ok "the Sure credential and subject travel over stdin" || bad "wrong Sure activation payload"
grep -q synthetic-only-secret <<<"$out" && bad "Sure activation printed its credential" || ok "Sure activation reports only health"
echo '{"console_accounts_client":{"sensitive":true,"value":null}}' >"$work/log/out-keycloak.json"
echo '{"admin_api_service_token":{"sensitive":true,"value":{"client_id":"ACCESS-ID.access","client_secret":"ACCESS-SECRET"}}}' >"$work/log/out-host.json"
if out="$(run console-handoff)"; then bad "handoff ran with no console_accounts_client output"; else ok "handoff stops when tofu/keycloak has no client output"; fi
[ -f "$work/kv/keycloak-customer_admin-api-token" ] && bad "handoff wrote one path before checking both" || ok "a stopped handoff writes nothing"
echo '{"console_accounts_client":{"sensitive":true,"value":{"client_id":"console-accounts","client_secret":"CONSOLE-SECRET"}}}' >"$work/log/out-keycloak.json"
out="$(run console-handoff)" && ok "console-handoff runs" || bad "console-handoff failed: $out"
[ "$(jq -cS . "$work/kv/keycloak-customer_console-accounts-client")" = '{"client_id":"console-accounts","client_secret":"CONSOLE-SECRET"}' ] && ok "console-accounts-client holds exactly client_id and client_secret" || bad "console-accounts-client: $(jq -c keys "$work/kv/keycloak-customer_console-accounts-client")"
[ "$(jq -cS . "$work/kv/keycloak-customer_admin-api-token")" = '{"client_id":"ACCESS-ID.access","client_secret":"ACCESS-SECRET"}' ] && ok "admin-api-token holds exactly client_id and client_secret" || bad "admin-api-token wrong"
grep -qE "CONSOLE-SECRET|ACCESS-SECRET|ACCESS-ID" <<<"$out" && bad "handoff printed a value" || ok "handoff prints names only"
grep -q -- "-cas=0 keycloak-customer/console-accounts-client -" "$work/log/bao.argv" && ok "handoff writes with check-and-set 0, values on stdin" || bad "handoff write form"
out="$(run console-handoff)" && grep -q "already in OpenBao with the same values, kept" <<<"$out" && ok "a second handoff keeps the same values" || bad "second handoff: $out"
echo '{"admin_api_service_token":{"sensitive":true,"value":{"client_id":"ACCESS-ID.access","client_secret":"ROTATED-SECRET"}}}' >"$work/log/out-host.json"
if out="$(run console-handoff)"; then bad "handoff accepted other values"; else ok "handoff stops when OpenBao holds other values"; fi
grep -q ACCESS-SECRET "$work/kv/keycloak-customer_admin-api-token" && ok "other values are never overwritten" || bad "handoff overwrote a stored key"
grep -q ROTATED-SECRET <<<"$out" && bad "handoff printed a value on refusal" || ok "nothing printed on refusal"
# bootstrap-delivery and management-handoff: the first durable client (#1191).
if out="$(run bootstrap-delivery)"; then bad "bootstrap delivery ran while the durable client is in OpenBao"; else ok "bootstrap delivery refused once the durable client exists"; fi
grep -q 'use mail-delivery' <<<"$out" && ok "the refusal names mail-delivery" || bad "refusal: $out"
out="$(run bootstrap-regrant)" && ok "bootstrap-regrant runs while the durable client is in OpenBao" || bad "bootstrap-regrant failed: $out"
grep -qx 'TF_VAR_management_client_id=platform-tofu' "$work/secrets/apply/keycloak.env" && ok "regrant puts the bootstrap client in the apply file" || bad "regrant apply file"
grep -q '^TF_VAR_management_' "$work/secrets/plan/keycloak.env" && bad "regrant left a management client in the plan file" || ok "regrant leaves no management client in the plan file"
grep -q "$adm" <<<"$out" && bad "bootstrap-regrant printed a secret" || ok "bootstrap-regrant prints names only"
mv "$work/kv/keycloak-customer_management-client" "$work/kv/management.aside"
if out="$(run bootstrap-regrant)"; then bad "regrant ran with no durable client"; else ok "bootstrap-regrant refused before the durable client exists"; fi
out="$(run bootstrap-delivery)" && ok "bootstrap-delivery runs" || bad "bootstrap-delivery failed: $out"
a="$work/secrets/apply/keycloak.env" p="$work/secrets/plan/keycloak.env"
grep -qx 'TF_VAR_management_client_id=platform-tofu' "$a" && grep -qx 'TF_VAR_management_auth_realm=master' "$a" &&
  grep -qx "TF_VAR_management_client_secret=$adm" "$a" && ok "apply file holds the bootstrap client" || bad "apply file: $(cut -d= -f1 "$a" | tr '\n' ' ')"
grep -q '^TF_VAR_management_' "$p" && bad "plan file holds a management client in bootstrap" || ok "plan file holds no management client"
for f in "$a" "$p"; do grep -qx 'TF_VAR_mail_token=MAIL-SECRET' "$f" && [ "$(stat -c %a "$f")" = 600 ] || bad "mail token or mode: $f"; done
ok "both files hold the mail token and stay 0600"
grep -q "$adm" <<<"$out" && bad "bootstrap-delivery printed a secret" || ok "bootstrap-delivery prints names only"
echo '{"management_client_secret":{"sensitive":true,"value":null}}' >"$work/log/out-keycloak.json"
if out="$(run management-handoff)"; then bad "handoff ran with no durable output"; else ok "management-handoff stops before the reviewed apply"; fi
[ -f "$work/kv/keycloak-customer_management-client" ] && bad "handoff stored with no output" || ok "nothing stored without the output"
echo '{"management_client_secret":{"sensitive":true,"value":"DURABLE-SECRET"}}' >"$work/log/out-keycloak.json"
if out="$(run management-handoff)"; then bad "handoff accepted a transport failure"; else ok "management-handoff stops when the durable client cannot sign in"; fi
[ "$(jq -r .secret "$work/kv/keycloak-customer_management-client")" = DURABLE-SECRET ] && ok "durable secret stored with check-and-set 0" || bad "durable secret not stored"
grep -qx 'TF_VAR_management_client_id=platform-tofu' "$a" && ok "a stopped handoff keeps the bootstrap client in place" || bad "apply file changed on a stop"
touch "$work/log/curl-ok"
out="$(run management-handoff)" && ok "management-handoff runs" || bad "management-handoff failed: $out"
grep -q "already in OpenBao with the same value, kept" <<<"$out" && ok "a second handoff keeps the same value" || bad "second handoff: $out"
for f in "$a" "$p"; do
  grep -qx 'TF_VAR_management_client_id=platform-management' "$f" && grep -qx 'TF_VAR_management_auth_realm=arcforge' "$f" &&
    grep -qx 'TF_VAR_management_client_secret=DURABLE-SECRET' "$f" && ! grep -q 'platform-tofu\|=master$' "$f" &&
    ok "$(basename "$(dirname "$f")") file holds the durable client, no bootstrap" || bad "$f: $(cut -d= -f1 "$f" | tr '\n' ' ')"
done
grep -qE "DURABLE-SECRET|TOKEN-SECRET|$adm" <<<"$out" && bad "management-handoff printed a secret" || ok "management-handoff prints names only"
echo '{"management_client_secret":{"sensitive":true,"value":"OTHER-SECRET"}}' >"$work/log/out-keycloak.json"
if out="$(run management-handoff)"; then bad "handoff accepted another value"; else ok "handoff stops when OpenBao holds another value"; fi
grep -q DURABLE-SECRET "$work/kv/keycloak-customer_management-client" && ok "the stored client is never overwritten" || bad "overwritten"
rm "$work/log/curl-ok" "$work/kv/keycloak-customer_management-client"
mv "$work/kv/management.aside" "$work/kv/keycloak-customer_management-client"
# Read-only capture must stop at transport failure, never enter apply or GET
# user records. The real filesystem publisher has its own focused regression.
before_tofu="$(wc -l <"$work/log/tofu.argv")"
cp "$work/log/curl.argv" "$work/log/curl.before-capture"
: >"$work/log/curl.argv"
if out="$(run profile-schema)"; then bad "capture accepted transport failure"; else ok "capture refuses failed authentication"; fi
[ "$(wc -l <"$work/log/tofu.argv")" = "$before_tofu" ] && ok "capture never runs provider apply or plan" || bad "capture ran platform-tofu"
grep -q '/realms/arcforge/protocol/openid-connect/token' "$work/log/curl.argv" && ok "capture selects existing durable application principal" || bad "capture used wrong principal"
[ -z "$(ls -A "$work/run")" ] && ok "failed capture removes private token files" || bad "failed capture left transient files"
: >"$work/log/curl.argv"
touch "$work/log/fail-management-lookup"
if out="$(run profile-schema)"; then bad "capture accepted ambiguous custody failure"; else ok "capture fails closed on ambiguous custody lookup"; fi
[ ! -s "$work/log/curl.argv" ] && ok "no bootstrap or remote request after custody lookup failure" || bad "lookup error selected authentication"
rm "$work/log/fail-management-lookup"
if out="$(run profile-schema-bootstrap)"; then bad "bootstrap capture accepted transport failure"; else ok "explicit bootstrap capture refuses failed authentication"; fi
grep -q '/realms/master/protocol/openid-connect/token' "$work/log/curl.argv" && ok "only explicit bootstrap operation selects existing master client" || bad "explicit bootstrap route missing"
cat "$work/log/curl.before-capture" >>"$work/log/curl.argv"

# 6. No value ever in argv or output; the token is revoked on every run.
if grep -qE "tunnel-SECRET|AKID-SECRET|SAK-SECRET|MAIL-SECRET|management-SECRET|CONSOLE-SECRET|ACCESS-SECRET|DURABLE-SECRET|TOKEN-SECRET|$adm" "$work/log/bao.argv" "$work/log/tofu.argv" "$work/log/ansible.argv" "$work/log/curl.argv"; then
  bad "a secret value reached argv"
else
  ok "no secret value in any argv"
fi
grep -qE "tunnel-SECRET|AKID-SECRET|SAK-SECRET|MAIL-SECRET|management-SECRET|$adm" <<<"$out" && bad "a secret value was printed" || ok "nothing secret printed"
[ "$(wc -l <"$work/log/revoked")" -ge 12 ] && ok "the OpenBao token is revoked on every run, failures too" || bad "revokes: $(wc -l <"$work/log/revoked")"

bash "$here/test-master-emergency-admin.sh"
python3 -I "$here/test-local-postgres.py"

echo "$pass passed, $fail failed"
[ "$fail" = 0 ]
