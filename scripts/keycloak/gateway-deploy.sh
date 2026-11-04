#!/usr/bin/env bash
# Customer Keycloak deploy steps (platform#170, #215 step 5.1). Root on
# prod-forge-gateway only, through `sudo platform-keycloak <step> <commit>`,
# which runs this file from that commit on main.
#
#   gateway-deploy.sh keys       put the tunnel token (tofu/keycloak-host
#                                output) and a new admin client secret in
#                                OpenBao, each once; check the R2 key is there
#   gateway-deploy.sh playbook   run playbooks/keycloak.yml with the keys
#   gateway-deploy.sh realm      apply tofu/keycloak with the admin client
#
# The keys live in OpenBao at secret/keycloak-customer/{tunnel,admin-client,
# r2-backup} (kv-v2). The gateway reads them at deploy; the box never calls
# OpenBao. mint-token --openbao-path keycloak-customer/r2-backup (#658) mints
# the R2 key, with fields r2_access_key_id and r2_secret_access_key. A key is written
# with check-and-set 0, so a second run never overwrites it. Values move
# through pipes, the environment and one root-only file under /run that
# lives only for the playbook; never in argv, never printed.
#
# shellcheck source-path=SCRIPTDIR source=../openbao/lib.sh
. "$(dirname "$0")/../openbao/lib.sh"

KV="${KEYCLOAK_KV:-keycloak-customer}"
PLATFORM_TOFU="${PLATFORM_TOFU:-/usr/local/sbin/platform-tofu}"
RUN_DIR="${KEYCLOAK_RUN_DIR:-/run}"

usage() { die "usage: gateway-deploy.sh keys|playbook|realm"; }
[ $# -eq 1 ] || usage
step="$1"
case "$step" in keys | playbook | realm) ;; *) usage ;; esac

need_root
need_tools bao jq openssl
BAO_ADDR="${BAO_ADDR:-$(bao_addr "$OPENBAO_HOST")}"
export BAO_ADDR
[ "$(bao_state)" = unsealed ] || die "OpenBao at $BAO_ADDR is not unsealed; nothing done"

run=""
cleanup() {
  [ -n "$run" ] && rm -rf "$run"
  [ -n "${BAO_TOKEN:-}" ] && bao token revoke -self >/dev/null 2>&1
  return 0
}
trap cleanup EXIT
BAO_TOKEN="$(BAO_TOKEN='' gateway_login)" || die "gateway cert sign-in failed"
export BAO_TOKEN

has() { bao kv get -mount=secret "$KV/$1" >/dev/null 2>&1; }
field() { bao kv get -mount=secret -field="$2" "$KV/$1"; }

keys() {
  if has tunnel; then
    say "tunnel token: already in OpenBao, kept"
  else
    # The tree is freshly fetched, so OpenTofu needs init before it reads state.
    "$PLATFORM_TOFU" tofu tofu/keycloak-host init -input=false -lockfile=readonly >&2 ||
      die "tofu init of tofu/keycloak-host failed"
    "$PLATFORM_TOFU" tofu tofu/keycloak-host output -json host_secrets |
      jq -er '.tunnel_token | select(length > 0)' |
      bao kv put -mount=secret -cas=0 "$KV/tunnel" token=- >/dev/null ||
      die "could not store the tunnel token (is tofu/keycloak-host applied?)"
    say "tunnel token: stored at secret/$KV/tunnel"
  fi
  if has admin-client; then
    say "admin client secret: already in OpenBao, kept"
  else
    openssl rand -hex 32 | bao kv put -mount=secret -cas=0 "$KV/admin-client" secret=- >/dev/null ||
      die "could not store the admin client secret"
    say "admin client secret: made and stored at secret/$KV/admin-client"
  fi
  has r2-backup || die "no secret/$KV/r2-backup: mint it first with mint-token --openbao-path keycloak-customer/r2-backup"
  say "R2 backup key: present"
}

playbook() {
  local f
  for f in tunnel admin-client r2-backup; do has "$f" || die "no secret/$KV/$f; run the keys step first"; done
  run="$(mktemp -d "$RUN_DIR/platform-keycloak.XXXXXX")"
  chmod 0700 "$run"
  (
    umask 077
    jq -n \
      --rawfile t <(field tunnel token) \
      --rawfile a <(field admin-client secret) \
      --rawfile k <(field r2-backup r2_access_key_id) \
      --rawfile s <(field r2-backup r2_secret_access_key) \
      '{tunnel_token: ($t | rtrimstr("\n")), admin_client_secret: ($a | rtrimstr("\n")),
        r2_access_key_id: ($k | rtrimstr("\n")), r2_secret_access_key: ($s | rtrimstr("\n"))}' \
      >"$run/host.json"
  )
  (cd "$REPO/ansible" && ansible-playbook playbooks/keycloak.yml --diff \
    -e "keycloak_controller_secrets=$run/host.json")
}

realm() {
  has admin-client || die "no secret/$KV/admin-client; run the keys step first"
  KEYCLOAK_CLIENT_ID=platform-tofu
  KEYCLOAK_CLIENT_SECRET="$(field admin-client secret)"
  # The SMTP password lives in OpenBao only, not in the plan and apply env
  # files (one copy, platform#549).
  has mail || die "no secret/$KV/mail: mint it first with mint-token --fields cf --openbao-path keycloak-customer/mail"
  TF_VAR_mail_token="$(field mail CLOUDFLARE_API_TOKEN)"
  export KEYCLOAK_CLIENT_ID KEYCLOAK_CLIENT_SECRET TF_VAR_mail_token
  "$PLATFORM_TOFU" apply tofu/keycloak
}

"$step"
