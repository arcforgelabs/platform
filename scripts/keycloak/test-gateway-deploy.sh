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
    while [ $# -gt 1 ]; do case "$1" in -mount=*) mount="${1#-mount=}" ;; -field=*) fieldname="${1#-field=}" ;; -cas=*) cas="${1#-cas=}" ;; *) break ;; esac; shift; done
    path="$1"; shift; f="$kv/${path//\//_}"
    [ "$mount" = secret ] || { echo "wrong mount" >&2; exit 2; }
    case "$op" in
      get) [ -f "$f" ] || exit 2; if [ -n "$fieldname" ]; then jq -r --arg k "$fieldname" '.[$k]' "$f"; else cat "$f"; fi ;;
      put)
        if [ "$cas" = 0 ] && [ -f "$f" ]; then echo "check-and-set failed" >&2; exit 2; fi
        obj='{}'
        for kvp in "$@"; do k="${kvp%%=*}"; v="${kvp#*=}"; [ "$v" = - ] && v="$(cat)"; obj="$(jq -c --arg k "$k" --arg v "$v" '.[$k]=$v' <<<"$obj")"; done
        echo "$obj" >"$f" ;;
    esac ;;
esac
B
cat >"$work/bin/platform-tofu" <<'T'
#!/usr/bin/env bash
echo "$* KEYCLOAK_CLIENT_SECRET=${KEYCLOAK_CLIENT_SECRET:+set}" >>"$LOG/tofu.argv"
# Like OpenTofu in a freshly fetched tree: no output before init.
[ "$*" = "tofu tofu/keycloak-host init -input=false -lockfile=readonly" ] && : >"$LOG/tofu-init"
if [ "$*" = "tofu tofu/keycloak-host output -json host_secrets" ]; then
  [ -f "$LOG/tofu-init" ] || { echo "Error: Backend initialization required" >&2; exit 1; }
  echo '{"tunnel_token":"tunnel-SECRET-1"}'
fi
[ "$1" = apply ] && [ -n "${KEYCLOAK_CLIENT_SECRET:-}" ] && echo "$KEYCLOAK_CLIENT_SECRET" >"$LOG/realm-secret"
[ "$1" = apply ] && [ -n "${TF_VAR_mail_token:-}" ] && echo "$TF_VAR_mail_token" >"$LOG/realm-mail"
exit 0
T
cat >"$work/bin/ansible-playbook" <<'A'
#!/usr/bin/env bash
echo "$*" >>"$LOG/ansible.argv"
f="${*: -1}"; f="${f#keycloak_controller_secrets=}"
stat -c %a "$f" >"$LOG/hostjson.mode"; stat -c %a "$(dirname "$f")" >"$LOG/rundir.mode"
cp "$f" "$LOG/hostjson.copy"
A
printf '#!/bin/sh\necho 0\n' >"$work/bin/id"
chmod +x "$work/bin/"*
touch "$work/log/bao.argv"

run() {
  env PATH="$work/bin:$PATH" LOG="$work/log" KVDIR="$work/kv" BAO_ADDR=https://openbao.test:8200 \
    PLATFORM_TOFU="$work/bin/platform-tofu" KEYCLOAK_RUN_DIR="$work/run" "$deploy" "$@" 2>&1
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
want='{"admin_client_secret":"'"$adm"'","r2_access_key_id":"AKID-SECRET","r2_secret_access_key":"SAK-SECRET","tunnel_token":"tunnel-SECRET-1"}'
[ "$(jq -cS . "$work/log/hostjson.copy")" = "$want" ] && ok "host.json holds the four fields, no stray newline" || bad "host.json: $(jq -cS . "$work/log/hostjson.copy")"

# 5. realm: stops without the mail token; then the client secret and the
# mail token go in the environment, not argv.
if out="$(run realm)"; then bad "realm ran with no mail token: $out"; else ok "realm stops when the mail token is missing"; fi
[ -f "$work/log/realm-secret" ] && bad "platform-tofu ran with no mail token" || ok "no apply without the mail token"
echo '{"CLOUDFLARE_API_TOKEN":"MAIL-SECRET"}' >"$work/kv/keycloak-customer_mail"
out="$(run realm)" && ok "realm step runs" || bad "realm failed: $out"
[ "$(cat "$work/log/realm-secret")" = "$adm" ] && ok "platform-tofu apply gets the admin secret in its environment" || bad "secret not passed"
[ "$(cat "$work/log/realm-mail" 2>/dev/null)" = MAIL-SECRET ] && ok "platform-tofu apply gets TF_VAR_mail_token from OpenBao" || bad "mail token not passed"

# 6. No value ever in argv or output; the token is revoked on every run.
if grep -qE "tunnel-SECRET|AKID-SECRET|SAK-SECRET|MAIL-SECRET|$adm" "$work/log/bao.argv" "$work/log/tofu.argv" "$work/log/ansible.argv"; then
  bad "a secret value reached argv"
else
  ok "no secret value in any argv"
fi
grep -qE "tunnel-SECRET|AKID-SECRET|SAK-SECRET|MAIL-SECRET|$adm" <<<"$out" && bad "a secret value was printed" || ok "nothing secret printed"
[ "$(wc -l <"$work/log/revoked")" -ge 5 ] && ok "the OpenBao token is revoked on every run, failures too" || bad "revokes: $(wc -l <"$work/log/revoked")"

echo "$pass passed, $fail failed"
[ "$fail" = 0 ]
