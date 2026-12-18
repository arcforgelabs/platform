#!/usr/bin/env bash
# Customer Keycloak deploy steps. Root on
# prod-forge-gateway only, through `sudo platform-keycloak <step> <commit>`,
# which runs this file from that commit on main.
#
#   gateway-deploy.sh keys       put the tunnel token (tofu/keycloak-host
#                                output) and a new admin client secret in
#                                OpenBao, each once; check the R2 key is there
#   gateway-deploy.sh playbook   fetch the pinned theme JAR, then run
#                                playbooks/keycloak.yml with the keys
#   gateway-deploy.sh realm      apply with durable arcforge management
#   gateway-deploy.sh mail-delivery  copy the management client and the mail
#                                token from OpenBao into plan/ and
#                                apply/keycloak.env (#1191)
#   gateway-deploy.sh console-handoff  the console's two Keycloak admin keys
#                                from state outputs into OpenBao (#1212)
#   migrate-management/check-management/retire-bootstrap: explicit cutover
#   master-events: master audit policy during bootstrap/private recovery
#   master-frontend: private browser sign-in origin for master
#
# The keys live in OpenBao at secret/keycloak-customer/{tunnel,admin-client,
# r2-backup,management-client,planetscale} (kv-v2). The gateway reads them at deploy; the box never calls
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
MANAGED_STATE=/var/lib/platform-keycloak/planetscale-source-floor
# platform-tofu apply runs one named commit of main (#1306 step 1b), not this
# tree. platform-keycloak unpacks this tree in a folder named by its commit,
# so the apply runs the same commit as this script.
COMMIT="${KEYCLOAK_COMMIT:-$(basename "$REPO")}"
tofu_apply() { # <stack>
  [[ "$COMMIT" =~ ^[0-9a-f]{40}$ ]] || die "this tree is not in a folder named by its commit; run it through platform-keycloak; nothing applied"
  "$PLATFORM_TOFU" apply "$1" "$COMMIT"
}
FETCH_THEME="${KEYCLOAK_FETCH_THEME:-$REPO/scripts/keycloak/fetch-theme.py}"

usage() { die "usage: gateway-deploy.sh keys|playbook|realm|mail-delivery|bootstrap-delivery|bootstrap-regrant|management-handoff|console-handoff|sure-activate|sure-personal|migrate-management|check-management|retire-bootstrap|master-events|master-frontend|master-admin-enroll|master-admin-activate|profile-schema|profile-schema-bootstrap|profile-review|profile-adopt|staff-status|staff-invite|connector-install|connector-failover|connector-token-check|connector-token-sync|postgres-intake|postgres-grant|postgres-prepare|postgres-cutover|postgres-recover|postgres-verify|postgres-retire"; }
[ $# -eq 1 ] || usage
step="$1"
case "$step" in keys | playbook | realm | mail-delivery | bootstrap-delivery | bootstrap-regrant | management-handoff | console-handoff | sure-activate | sure-personal | migrate-management | check-management | retire-bootstrap | master-events | master-frontend | master-admin-enroll | master-admin-activate | profile-schema | profile-schema-bootstrap | profile-review | profile-adopt | staff-status | staff-invite | connector-install | connector-failover | connector-token-check | connector-token-sync | postgres-intake | postgres-grant | postgres-prepare | postgres-cutover | postgres-recover | postgres-verify | postgres-retire) ;; *) usage ;; esac

need_root
# Keep this exact bash invocation in place until the gateway has attached
# its lifetime guardian and handed over the terminal. Some steps exec
# Ansible immediately and would otherwise race the guardian's startup.
if [ -n "${PLATFORM_JOB_CONTEXT:-}" ]; then
  /usr/local/libexec/platform-runner/platform-job-context check "$$" ||
    die "the gateway did not admit the Keycloak job"
fi

# This handoff only needs the reviewed Keycloak state read and the pinned
# SSH connection to the dedicated Sure host.
if [[ "$step" == sure-personal ]]; then
  "$PLATFORM_TOFU" output tofu/keycloak | python3 -IB "$REPO/tofu/sure-host/personal/activate.py"
  exit
fi
if [[ "$step" == sure-activate ]]; then
  credentials="$("$PLATFORM_TOFU" output tofu/keycloak |
    jq -er '
      .sure_finance_activation.value |
      select(type == "object") |
      select(.client_secret | type == "string" and test("^[A-Za-z0-9._-]{16,256}$")) |
      select(.owner_subject | type == "string" and test("^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")) |
      select(.owner_email | type == "string" and test("^[a-z0-9][a-z0-9._+-]*@[a-z0-9-]+([.][a-z0-9-]+)+$")) |
      .client_secret, .owner_subject, .owner_email
    ')" || die "Sure activation data is missing or invalid; no connection opened"
  printf '%s\n' "$credentials" |
    ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o HostKeyAlias=sure-1 -o ConnectTimeout=10 root@sure-1 /usr/local/sbin/sure-activate
  exit
fi

# The two connector jobs use the token already on prod-keycloak.
# They need no OpenBao lookup or theme download.
case "$step" in
  connector-install | connector-failover)
    [ ! -f "$MANAGED_STATE" ] || die "use postgres-verify for the two-host production deployment"
    cd "$REPO/ansible" || die "could not open the Keycloak playbook directory"
    exec ansible-playbook playbooks/keycloak-connector.yml --limit prod-keycloak \
      -e "connector_operation=${step#connector-}"
    ;;
  postgres-recover | postgres-verify | postgres-retire)
    if [[ "$step" == postgres-retire && ! -f "$MANAGED_STATE" ]]; then
      die "the gateway has no managed-writer source floor"
    fi
    cd "$REPO/ansible" || die "could not open the Keycloak playbook directory"
    exec ansible-playbook "playbooks/keycloak-$step.yml"
    ;;
esac
# Local artifact operations neither read credentials nor contact a provider.
case "$step" in
  profile-review | profile-adopt)
    need_tools python3
    python3 "$REPO/scripts/keycloak/adopt-profile-schema.py" "${step#profile-}"
    exit "$?"
    ;;
esac
need_tools bao jq openssl
BAO_ADDR="${BAO_ADDR:-$(bao_any_addr)}"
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

connector-token-sync() {
  # The signed-in gateway carries the value in root-only files and through
  # stdin. OpenTofu reads only the saved output and never contacts Cloudflare.
  run="$(mktemp -d "$RUN_DIR/platform-keycloak.XXXXXX")"
  "$PLATFORM_TOFU" tofu tofu/keycloak-host init -input=false -lockfile=readonly >"$run/tofu-init.log" 2>&1 ||
    die "could not initialize the Keycloak host state reader"
  "$PLATFORM_TOFU" tofu tofu/keycloak-host output -json host_secrets >"$run/host.json" 2>"$run/tofu-output.log" ||
    die "could not read the saved Keycloak host token"
  bao kv get -format=json -mount=secret "$KV/tunnel" >"$run/vault.json" 2>"$run/bao-get.log" ||
    die "could not read the current connector token and its version"
  python3 "$REPO/scripts/keycloak/stage-connector-token.py" "$run" ||
    die "saved and stored connector tokens do not identify the same tunnel"
  local check_only=false
  if [ "$step" = connector-token-check ]; then
    check_only=true
    [ ! -f "$run/update-version" ] || die "OpenBao and saved state have different tunnel tokens"
  fi
  if [ -f "$run/update-version" ]; then
    bao kv put -mount=secret "-cas=$(cat "$run/update-version")" "$KV/tunnel" token=- \
      <"$run/tunnel-token" >"$run/bao-put.log" 2>&1 ||
      die "could not save the connector token at the expected OpenBao version; reconcile before retry"
    say "Connector token saved to OpenBao"
  else
    say "OpenBao already has the saved connector token"
  fi
  (
    cd "$REPO/ansible"
    ansible-playbook playbooks/keycloak-connector-token.yml --limit prod-keycloak \
      -e "connector_token_check=$check_only" -e "connector_token_source=$run/tunnel-token"
  )
}

stage_playbook() {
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
  # The theme JAR is on a release of the private repo: fetched here with a
  # read-only token, checked against the role's pin, copied to the box.
  "$FETCH_THEME" "$REPO/ansible/roles/keycloak/defaults/main.yml" "$run/theme.jar" ||
    die "could not fetch the pinned theme JAR; nothing changed on the box"
}

playbook() {
  if [ -f "$MANAGED_STATE" ]; then
    postgres_playbook roll
    return
  fi
  stage_playbook
  (cd "$REPO/ansible" && ansible-playbook playbooks/keycloak.yml --diff \
    -e "keycloak_theme_jar=$run/theme.jar" \
    -e "keycloak_controller_secrets=$run/host.json")
}

postgres-intake() {
  local host username password
  [ -t 0 ] || die "use the attended hardware terminal"
  read -rs -p 'PlanetScale direct Sydney endpoint: ' host && printf '\n' || die 'connection entry cancelled'
  read -rs -p 'PlanetScale role username: ' username && printf '\n' || die 'connection entry cancelled'
  read -rs -p 'PlanetScale role password: ' password && printf '\n' || die 'connection entry cancelled'
  [[ "$host" =~ ^aws-ap-southeast-2-[0-9]+[.]pg[.]psdb[.]cloud$ &&
     "$username" =~ ^pscale_api_[a-z0-9]+[.]uyuuhs590znj$ &&
     "$password" =~ ^[A-Za-z0-9_-]{24,}$ ]] || die "connection is not for the direct Sydney Keycloak branch"
  # printf is a Bash builtin. No password is put in another process's argv.
  printf '%s\n' "$host" "$username" "$password" |
    jq -Rn '[inputs] | {host:.[0],username:.[1],password:.[2]}' |
    bao kv put -mount=secret -cas=0 "$KV/planetscale" - >/dev/null 2>&1 ||
      die "OpenBao did not accept a new login at the fixed path"
  say "Saved the production Keycloak login in OpenBao"
}

postgres-grant() {
  local host username admin password client=/usr/lib/postgresql/18/bin/psql
  [ -t 0 ] || die "use the attended hardware terminal"
  [ ! -f "$MANAGED_STATE" ] || die "the managed writer is already live"
  [ -x "$client" ] || die "the PostgreSQL 18 client is missing from the installed gateway"
  host="$(field planetscale host)" && username="$(field planetscale username)" ||
    die "save the dedicated application login first"
  [[ "$host" =~ ^aws-ap-southeast-2-[0-9]+[.]pg[.]psdb[.]cloud$ &&
     "$username" =~ ^pscale_api_[a-z0-9]+[.]uyuuhs590znj$ ]] ||
    die "the saved credentials are not for the Sydney Keycloak branch"
  read -rs -p 'Temporary PlanetScale administrative role username: ' admin && printf '\n' || die 'grant cancelled'
  read -rs -p 'Temporary PlanetScale administrative role password: ' password && printf '\n' || die 'grant cancelled'
  [[ "$admin" =~ ^pscale_api_[a-z0-9]+[.]uyuuhs590znj$ && "$admin" != "$username" &&
     "$password" =~ ^[A-Za-z0-9_-]{24,}$ ]] || die "use a separate temporary admin login for the same branch"
  # Run only the schema grant, under the schema owner's identity. Keep the
  # temporary password in the environment of this one process.
  PGHOST="$host" PGPORT=5432 PGDATABASE=postgres PGUSER="$admin" PGPASSWORD="$password" \
    PGSSLMODE=verify-full PGSSLROOTCERT=/etc/ssl/certs/ca-certificates.crt PGSSLNEGOTIATION=direct \
    PGCONNECT_TIMEOUT=10 PGTARGETSESSIONATTRS=read-write \
    "$client" -Xq -v ON_ERROR_STOP=1 --set="keycloak_role=${username%%.*}" >/dev/null 2>&1 <<'SQL' ||
BEGIN;
SET LOCAL ROLE postgres;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '15s';
GRANT CREATE ON SCHEMA public TO :"keycloak_role";
SELECT 1 / CASE WHEN has_schema_privilege(:'keycloak_role', 'public', 'CREATE') THEN 1 ELSE 0 END;
COMMIT;
SQL
    die "PlanetScale did not accept the public schema grant"
  say "Granted the dedicated login CREATE on the public schema"
}

postgres_playbook() {
  local name="$1" status=0
  if [ "$name" = prepare ]; then
    [ ! -f "$MANAGED_STATE" ] || die "the managed database is already live"
  fi
  if [ "$name" = prepare ] || [ "$name" = cutover ] || [ "$name" = roll ]; then
    stage_playbook
    jq -e '
      def secret: type == "string" and length > 0 and . != "null";
      (.tunnel_token | secret) and (.admin_client_secret | secret and length >= 32)
      and (.r2_access_key_id | secret) and (.r2_secret_access_key | secret)
    ' "$run/host.json" >/dev/null || die "incomplete Keycloak secrets; no production work ran"
    (
      umask 077
      bao kv get -format=json -mount=secret "$KV/planetscale" 2>/dev/null |
        jq -e '.data.data | select(keys == ["host","password","username"])' >"$run/postgres.json" || exit 1
      jq -e --slurpfile pg "$run/postgres.json" 'select(($pg | length) == 1) | .postgres = $pg[0]' \
        "$run/host.json" >"$run/combined.json"
    ) || die "could not read or stage the dedicated PlanetScale role"
  fi
  (
    cd "$REPO/ansible" || exit 1
    if [ "$name" != recover ]; then
      ansible-playbook "playbooks/keycloak-postgres-$name.yml" \
        -e "keycloak_controller_secrets=$run/combined.json" -e "keycloak_theme_jar=$run/theme.jar" \
        -e "keycloak_cutover_source=$COMMIT"
    else
      ansible-playbook "playbooks/keycloak-postgres-$name.yml"
    fi
  ) || status=$?
  if [ "$status" -ne 0 ]; then
    if [ "$name" = cutover ]; then
      say "Cutover interrupted; checking whether the original writer can safely resume"
      postgres_playbook recover || say "Local recovery did not run or did not complete; reconcile the writer boundary in the journal"
    fi
    return "$status"
  fi
}

# Explicit provider variables override the legacy KEYCLOAK_* env entries.
# Normal applies never fall back to master authentication.
management_env() {
  has management-client || die "no secret/$KV/management-client; run migrate-management first"
  TF_VAR_management_auth_realm=arcforge
  TF_VAR_management_client_id=platform-management
  TF_VAR_management_client_secret="$(field management-client secret)"
  [ -n "$TF_VAR_management_client_secret" ] && [ "$TF_VAR_management_client_secret" != null ] || die "empty management secret"
  export TF_VAR_management_auth_realm TF_VAR_management_client_id TF_VAR_management_client_secret
}

mail_env() {
  has mail || die "no secret/$KV/mail: mint it first with mint-token --fields cf --openbao-path keycloak-customer/mail"
  TF_VAR_mail_token="$(field mail CLOUDFLARE_API_TOKEN)"
  export TF_VAR_mail_token
}

# Put the named exported values into plan/ and apply/keycloak.env, the files
# that platform-tofu gives this stack's plan and apply. OpenBao stays the
# source: a later run replaces each copy. Only these names change (and the
# extra names to drop, the first argument); every other line is kept. Both
# files must already be root-owned 0600 regular files, checked before either
# changes. Prints names only, never a value.
deliver_env() { # "<extra names to drop>" <name>...
  need_tools python3
  python3 - "$@" <<'PY'
import os
import pathlib
import stat
import sys
import tempfile

root = pathlib.Path(os.environ.get("KEYCLOAK_SECRETS_DIR", "/etc/arcforge/secrets/platform"))
names = sys.argv[2:]
drop = set(sys.argv[1].split()) | set(names)
modes = os.environ.get("KEYCLOAK_DELIVER_MODES", "plan apply").split()
if modes not in (["plan", "apply"], ["apply"]):
    raise SystemExit("delivery modes must be plan and apply, or apply only")
paths = [root / mode / "keycloak.env" for mode in ("plan", "apply")]
# Validate both existing files and every value before changing either file.
for path in paths:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600:
        raise SystemExit("provider delivery file must already be a root-owned regular 0600 file")
values = {name: os.environ.get(name, "") for name in names}
for name, value in values.items():
    if not value or value == "null" or any(c in value for c in "\r\n"):
        raise SystemExit(f"invalid value for {name}; nothing delivered")
for path in paths:
    lines = [line for line in path.read_text().splitlines()
             if line.split("=", 1)[0] not in drop]
    if path.parent.name in modes:
        lines += [f"{name}={value}" for name, value in values.items()]
    fd, name = tempfile.mkstemp(prefix=".keycloak-delivery-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as f:
            f.write("\n".join(lines) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)
print("delivered " + " ".join(names) + " to " + " and ".join(m + "/keycloak.env" for m in modes)
      + ("; removed them from plan/keycloak.env" if modes == ["apply"] else ""))
PY
}

# The plan and apply routes (platform-reviewed-plan, platform-reviewed-apply,
# #1191) read only these files, so this copies there the two inputs that the
# realm step takes from OpenBao: the durable management client (as
# migrate-management does) and the mail token. Run again after either is
# rotated.
mail_delivery() {
  management_env
  mail_env
  deliver_env "KEYCLOAK_CLIENT_ID KEYCLOAK_CLIENT_SECRET KEYCLOAK_ACCESS_TOKEN" \
    TF_VAR_management_auth_realm TF_VAR_management_client_id TF_VAR_management_client_secret TF_VAR_mail_token
}

# The first apply that makes the durable management client (#1191). It is
# not in OpenBao yet, so the only principal is the existing master bootstrap
# client. This puts that client in apply/keycloak.env ONLY (the count and the
# reviewed apply read it; the plan file gets none) and the mail token in both
# files. Run the count, the reviewed apply with Samuel's order, then
# management-handoff, which puts the durable client in place of this one.
# Refused once the durable client is in OpenBao: then mail-delivery is the step.
bootstrap_delivery() {
  has management-client && die "secret/$KV/management-client exists: use mail-delivery; nothing delivered"
  bootstrap_env
  mail_env
  deliver_env "KEYCLOAK_CLIENT_ID KEYCLOAK_CLIENT_SECRET KEYCLOAK_ACCESS_TOKEN" TF_VAR_mail_token
  KEYCLOAK_DELIVER_MODES=apply deliver_env "" \
    TF_VAR_management_auth_realm TF_VAR_management_client_id TF_VAR_management_client_secret
  say "bootstrap client in apply/keycloak.env only, until management-handoff"
}

# A new realm-management role for the durable client (#1357). Keycloak refuses
# to let a client grant itself an admin role it does not hold, so the reviewed
# apply that adds it runs once with the master bootstrap client, the same way
# the first apply did: this puts that client in apply/keycloak.env ONLY (the
# plan file gets none; the mail token stays). Run the count, the reviewed apply
# with Samuel's order, then management-handoff, which keeps the stored durable
# client and puts it back in both files. Refused before the durable client
# exists: then bootstrap-delivery is the step.
bootstrap_regrant() {
  has management-client || die "no secret/$KV/management-client: use bootstrap-delivery; nothing delivered"
  bootstrap_env
  KEYCLOAK_DELIVER_MODES=apply deliver_env "" \
    TF_VAR_management_auth_realm TF_VAR_management_client_id TF_VAR_management_client_secret
  say "bootstrap client in apply/keycloak.env only, until management-handoff"
}

# After the reviewed apply that made platform-management: its secret from
# the state output to OpenBao (check-and-set 0; the same value is kept, any
# other value stops), a check that it reaches the arcforge realm and gets
# HTTP 403 for master, then the durable client in both key files in place of
# the bootstrap client. This is migrate-management without its ungated apply
# and its terminal plan: the next count is the full plan. Names only.
management_handoff() {
  run="$(mktemp -d "$RUN_DIR/platform-keycloak.XXXXXX")"
  chmod 0700 "$run"
  (
    umask 077
    "$PLATFORM_TOFU" output tofu/keycloak |
      jq -er '.management_client_secret.value | select(type == "string" and length > 0 and (test("[\\r\\n]") | not))' \
        >"$run/durable-secret" ||
      die "no management_client_secret output: run the reviewed apply of tofu/keycloak first; nothing changed"
    if has management-client; then
      [ "$(field management-client secret)" = "$(cat "$run/durable-secret")" ] ||
        die "secret/$KV/management-client holds another value; not overwritten; nothing delivered"
      say "management client: already in OpenBao with the same value, kept"
    else
      tr -d '\n' <"$run/durable-secret" | bao kv put -mount=secret -cas=0 "$KV/management-client" secret=- >/dev/null ||
        die "could not store the management client; the bootstrap client stays in apply/keycloak.env"
      say "management client: stored at secret/$KV/management-client"
    fi
    rm -f "$run/durable-secret"
  )
  management_access
  deliver_env "KEYCLOAK_CLIENT_ID KEYCLOAK_CLIENT_SECRET KEYCLOAK_ACCESS_TOKEN" \
    TF_VAR_management_auth_realm TF_VAR_management_client_id TF_VAR_management_client_secret TF_VAR_mail_token
  say "durable client in place of the bootstrap client; bootstrap NOT retired; run the count again for the full plan"
}

# The console's two keys for the Keycloak admin API, from encrypted state to
# OpenBao (#1212, #1166): the console-accounts client (tofu/keycloak) and the
# Access service token of the admin route (tofu/keycloak-host). Each path gets
# exactly client_id and client_secret, written once with check-and-set 0. A
# second run keeps a path that holds the same values and stops on a path that
# holds other values: rotation is its own reviewed step. Names only.
console_handoff() {
  run="$(mktemp -d "$RUN_DIR/platform-keycloak.XXXXXX")"
  chmod 0700 "$run"
  (
    umask 077
    "$PLATFORM_TOFU" output tofu/keycloak >"$run/keycloak.json" ||
      die "could not read tofu/keycloak outputs; nothing written"
    "$PLATFORM_TOFU" output tofu/keycloak-host >"$run/host.json" ||
      die "could not read tofu/keycloak-host outputs; nothing written"
    jq -ce '.console_accounts_client.value | select(type == "object") | {client_id, client_secret}' \
      "$run/keycloak.json" >"$run/console-accounts-client" ||
      die "no console_accounts_client output: apply tofu/keycloak first; nothing written"
    jq -ce '.admin_api_service_token.value | select(type == "object") | {client_id, client_secret}' \
      "$run/host.json" >"$run/admin-api-token" ||
      die "no admin_api_service_token output: apply tofu/keycloak-host with the admin route first; nothing written"
    rm -f "$run/keycloak.json" "$run/host.json"
    local f
    for f in console-accounts-client admin-api-token; do
      jq -e 'all(.[]; type == "string" and length > 0 and (test("[\\r\\n]") | not))' "$run/$f" >/dev/null ||
        die "the $f output is not two plain values; nothing written"
    done
    for f in console-accounts-client admin-api-token; do
      if has "$f"; then
        bao kv get -mount=secret -format=json "$KV/$f" | jq -cS '.data.data' >"$run/$f.stored"
        if [ "$(jq -cS . "$run/$f")" = "$(cat "$run/$f.stored")" ]; then
          say "$f: already in OpenBao with the same values, kept"
          continue
        fi
        die "$f: OpenBao holds other values; not overwritten (rotation is a separate reviewed step)"
      fi
      bao kv put -mount=secret -cas=0 "$KV/$f" - <"$run/$f" >/dev/null ||
        die "could not store $f"
      say "$f: stored at secret/$KV/$f (client_id, client_secret)"
    done
  )
}

bootstrap_env() {
  has admin-client || die "no secret/$KV/admin-client; use the existing private host recovery procedure"
  TF_VAR_management_auth_realm=master
  TF_VAR_management_client_id=platform-tofu
  TF_VAR_management_client_secret="$(field admin-client secret)"
  export TF_VAR_management_auth_realm TF_VAR_management_client_id TF_VAR_management_client_secret
}

realm() {
  management_env
  mail_env
  tofu_apply tofu/keycloak
}

# Fixed private origin. Secrets and bearer headers travel in 0600 files,
# never argv. Transport failure is not an authorization-denied receipt.
admin_session() {
  need_tools curl
  [ -n "$run" ] || run="$(mktemp -d "$RUN_DIR/platform-keycloak.XXXXXX")"
  printf '%s' "$TF_VAR_management_client_secret" >"$run/client-secret"
  curl --fail --silent --show-error --connect-timeout 10 --max-time 30 \
    --data-urlencode grant_type=client_credentials \
    --data-urlencode "client_id=$TF_VAR_management_client_id" \
    --data-urlencode "client_secret@$run/client-secret" \
    "https://prod-keycloak.tail652898.ts.net/realms/$TF_VAR_management_auth_realm/protocol/openid-connect/token" >"$run/token.json"
  jq -er '"Authorization: Bearer " + (.access_token | select(type == "string" and length > 0))' \
    "$run/token.json" >"$run/header"
}

admin_get() {
  curl --fail --silent --show-error --connect-timeout 10 --max-time 30 \
    --header "@$run/header" "https://prod-keycloak.tail652898.ts.net/admin/realms/$1"
}

# Public application staff only: the fixed state output is the allowlist, not
# an email search or a caller-supplied subject. No private realm/bootstrap path.
staff() {
  local email subject status actions
  management_env
  run="$(mktemp -d "$RUN_DIR/platform-keycloak.XXXXXX")"
  # The existing output mode initializes without a terminal. Filter its full
  # envelope in the pipe: unrelated sensitive outputs are never stored/printed.
  "$PLATFORM_TOFU" output tofu/keycloak |
    jq -e '.application_staff_subjects.value' >"$run/staff.json" ||
    die "could not read managed staff output; nothing sent"
  jq -e 'type == "object" and all(to_entries[];
    (.key | test("^[a-z0-9][a-z0-9._+-]*@[a-z0-9-]+([.][a-z0-9-]+)+$")) and
    .key != "identity@arcforge.au" and (.value.enabled | type == "boolean") and
    (.value.subject | type == "string" and test("^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$"))) and
    ([.[].subject] | length == (unique | length))' "$run/staff.json" >/dev/null ||
    die "invalid managed staff output; reconcile tofu/keycloak before continuing"
  if [ "$step" = staff-invite ]; then
    read -r email || die "supply one managed staff email on stdin"
    jq -e --arg email "$email" 'has($email)' "$run/staff.json" >/dev/null ||
      die "email is not in application_staff_subjects; nothing sent"
    jq --arg email "$email" 'with_entries(select(.key == $email))' "$run/staff.json" >"$run/selected.json"
  else
    cp "$run/staff.json" "$run/selected.json"
  fi
  admin_session
  : >"$run/status.jsonl"
  while IFS=$'	' read -r email subject; do
    admin_get "arcforge/users/$subject" >"$run/user.json"
    jq -e --arg email "$email" --arg subject "$subject" '
      .id == $subject and .email == $email and .username == $email and
      (.enabled | type == "boolean") and (.emailVerified | type == "boolean") and
      (.requiredActions | type == "array" and all(.[]; type == "string"))' "$run/user.json" >/dev/null ||
      die "managed subject/email mismatch or invalid user state; nothing sent"
    jq --arg email "$email" --slurpfile roster "$run/staff.json" '
      {email: .email, subject: .id, managed_enabled: $roster[0][$email].enabled,
       enabled: .enabled, email_verified: .emailVerified, required_actions: .requiredActions}' \
      "$run/user.json" >>"$run/status.jsonl"
    [ "$step" = staff-invite ] || continue
    if ! jq -e --arg email "$email" '.[$email].enabled' "$run/staff.json" >/dev/null ||
       ! jq -e '.enabled' "$run/user.json" >/dev/null; then
      say "staff invitation skipped: disabled managed subject $subject"
      return
    fi
    # Send only outstanding stock enrollment actions, never reset a completed
    # password/MFA or mark ownership verified. Unknown actions need review.
    jq -e 'all(.requiredActions[];
      . == "VERIFY_EMAIL" or . == "CONFIGURE_TOTP" or . == "UPDATE_PASSWORD")' "$run/user.json" >/dev/null ||
      die "unexpected required action; review user state before invitation"
    jq '(.requiredActions + (if .emailVerified then [] else ["VERIFY_EMAIL"] end)) | unique' \
      "$run/user.json" >"$run/actions.json"
    actions="$(jq length "$run/actions.json")"
    if [ "$actions" = 0 ]; then
      say "staff invitation skipped: enrollment complete for subject $subject"
      return
    fi
    # Keycloak's stock execute-actions-email endpoint uses PUT, not POST.
    # Never retry: a timeout may have already delivered the email. Suppress the
    # response body (which is not an enrollment/delivery receipt).
    if ! status="$(curl --silent --show-error --connect-timeout 10 --max-time 30 \
      --request PUT --header "@$run/header" --header 'Content-Type: application/json' \
      --data-binary "@$run/actions.json" --output "$run/invite-response" --write-out '%{http_code}' \
      "https://prod-keycloak.tail652898.ts.net/admin/realms/arcforge/users/$subject/execute-actions-email?lifespan=3600")"; then
      die "invitation outcome uncertain; do not retry; inspect Keycloak/mail events and recipient first"
    fi
    [ "$status" = 204 ] ||
      die "invitation not confirmed (HTTP $status); do not retry; inspect Keycloak/mail events and recipient first"
    say "Keycloak accepted staff action email for subject $subject (3600 seconds); delivery and enrollment not yet proven"
  done < <(jq -r 'to_entries[] | [.key, .value.subject] | @tsv' "$run/selected.json")
  if [ "$step" = staff-status ]; then jq -s . "$run/status.jsonl"; fi
}

profile_schema() {
  need_tools python3
  # Authentication choice is an explicit fixed operation, never inferred from
  # a failed lookup (which may mean transport/ACL failure, not absent custody).
  if [ "$step" = profile-schema-bootstrap ]; then bootstrap_env; else management_env; fi
  admin_session
  admin_get arcforge/users/profile >"$run/profile.json"
  python3 "$REPO/scripts/keycloak/store-profile-schema.py" <"$run/profile.json"
}

# The durable client reaches the arcforge realm and is refused master.
management_access() {
  management_env
  mail_env
  admin_session
  admin_get arcforge >"$run/realm.json"
  jq -e '.realm == "arcforge"' "$run/realm.json" >/dev/null || die "wrong management realm"
  local status
  status="$(curl --silent --show-error --connect-timeout 10 --max-time 30 \
    --output "$run/master-denial.json" --write-out '%{http_code}' \
    --header "@$run/header" https://prod-keycloak.tail652898.ts.net/admin/realms/master)"
  [ "$status" = 403 ] || die "management credential must receive HTTP 403 for master (got $status)"
}

check_management() {
  management_access
  # Real full refresh/plan: all current resources must be reachable. A leftover
  # master-events resource fails here rather than tempting a wider role grant.
  "$PLATFORM_TOFU" tofu tofu/keycloak init -input=false -lockfile=readonly
  "$PLATFORM_TOFU" tofu tofu/keycloak plan -input=false
  say "management credential validated (this check changes no client)"
}

migrate_management() {
  bootstrap_env
  mail_env
  tofu_apply tofu/keycloak
  if ! has management-client; then
    run="$(mktemp -d "$RUN_DIR/platform-keycloak.XXXXXX")"
    # The apply ran in its own fetched tree, which is gone. This tree needs
    # its own init before OpenTofu reads state.
    "$PLATFORM_TOFU" tofu tofu/keycloak init -input=false -lockfile=readonly >&2 ||
      die "tofu init of tofu/keycloak failed; bootstrap retained"
    "$PLATFORM_TOFU" tofu tofu/keycloak output -raw management_client_secret >"$run/durable-secret" ||
      die "could not read durable credential; bootstrap retained"
    [ -s "$run/durable-secret" ] || die "empty durable credential; bootstrap retained"
    bao kv put -mount=secret -cas=0 "$KV/management-client" secret=- <"$run/durable-secret" >/dev/null ||
      die "could not store durable credential; bootstrap retained"
  fi
  check_management
  # Existing plan/apply callers read these delivery files. OpenBao remains
  # authoritative; merge only this client's fields, preserving provider keys.
  # Do not retire bootstrap if custody/placement for either caller fails.
  deliver_env "KEYCLOAK_CLIENT_ID KEYCLOAK_CLIENT_SECRET KEYCLOAK_ACCESS_TOKEN" \
    TF_VAR_management_auth_realm TF_VAR_management_client_id TF_VAR_management_client_secret
  check_management
  say "durable route ready; bootstrap NOT retired; retire-bootstrap is a separate reviewed operator step"
}

# This existing owner maintains master audit policy during bootstrap/recovery.
# Never widen the application-realm client's grants to retain a historical
# Terraform master resource. Preserve unrelated audit listeners.
master_events() {
  bootstrap_env
  admin_session
  admin_get master/events/config >"$run/master-events.json"
  jq '. + {eventsEnabled:true, eventsExpiration:7776000, adminEventsEnabled:true,
    adminEventsDetailsEnabled:true} | .eventsListeners = ((.eventsListeners // []) + ["jboss-logging"] | unique)' \
    "$run/master-events.json" >"$run/master-events-next.json"
  curl --fail --silent --show-error --connect-timeout 10 --max-time 30 \
    --request PUT --header "@$run/header" --header 'Content-Type: application/json' \
    --data-binary "@$run/master-events-next.json" \
    https://prod-keycloak.tail652898.ts.net/admin/realms/master/events/config
  admin_get master/events/config | jq -e '.eventsEnabled and .adminEventsEnabled and
    .adminEventsDetailsEnabled and .eventsExpiration == 7776000 and
    (.eventsListeners | index("jboss-logging") != null)' >/dev/null
  say "master audit policy applied by platform-keycloak; recovery credential retained"
}

master_frontend() {
  local origin=https://prod-keycloak.tail652898.ts.net
  bootstrap_env
  admin_session
  # Keycloak's realm PUT replaces custom attributes and defaults omitted
  # device authorization settings, so carry those fields through the update.
  admin_get master | jq -e '
    select(.realm == "master")
    | {attributes: (.attributes // {}), oauth2DeviceCodeLifespan, oauth2DevicePollingInterval}
  ' >"$run/master-settings.json" || die "could not read master realm settings"

  if ! jq -e --arg origin "$origin" '.attributes.frontendUrl == $origin' "$run/master-settings.json" >/dev/null; then
    jq --arg origin "$origin" '.attributes.frontendUrl = $origin' "$run/master-settings.json" \
      >"$run/master-frontend.json"
    curl --fail --silent --show-error --connect-timeout 10 --max-time 30 \
      --request PUT --header "@$run/header" --header 'Content-Type: application/json' \
      --data-binary "@$run/master-frontend.json" "$origin/admin/realms/master" >/dev/null
  fi

  curl --fail --silent --show-error --connect-timeout 10 --max-time 30 \
    "$origin/realms/master/.well-known/openid-configuration" |
    jq -e --arg issuer "$origin/realms/master" '.issuer == $issuer' >/dev/null ||
    die "private master discovery did not report the expected issuer"
  say "master sign-in origin verified at $origin"
}

retire_bootstrap() {
  check_management
  local answer client status
  read -r -p 'Reviewed Deploy confirms private host recovery and master-events handoff. Type retire platform-tofu: ' answer
  [ "$answer" = 'retire platform-tofu' ] || die "bootstrap not retired"
  bootstrap_env
  admin_session
  admin_get 'master/clients?clientId=platform-tofu' >"$run/bootstrap-clients.json"
  client="$(jq -er 'select(length == 1) | .[0] | select(.clientId == "platform-tofu") | .id' "$run/bootstrap-clients.json")"
  [[ "$client" =~ ^[a-zA-Z0-9-]+$ ]] || die "unexpected bootstrap client id"
  admin_get "master/clients/$client" >"$run/bootstrap.json"
  jq '.enabled = false' "$run/bootstrap.json" >"$run/bootstrap-disabled.json"
  curl --fail --silent --show-error --connect-timeout 10 --max-time 30 \
    --request PUT --header "@$run/header" --header 'Content-Type: application/json' \
    --data-binary "@$run/bootstrap-disabled.json" \
    "https://prod-keycloak.tail652898.ts.net/admin/realms/master/clients/$client"
  # A failed request alone never proves retirement. Require Keycloak's actual
  # invalid_client response, then independently revalidate the durable route.
  status="$(curl --silent --show-error --connect-timeout 10 --max-time 30 \
    --output "$run/retired-token.json" --write-out '%{http_code}' \
    --data-urlencode grant_type=client_credentials \
    --data-urlencode client_id=platform-tofu \
    --data-urlencode "client_secret@$run/client-secret" \
    https://prod-keycloak.tail652898.ts.net/realms/master/protocol/openid-connect/token)"
  [ "$status" = 401 ] && jq -e '.error == "invalid_client"' "$run/retired-token.json" >/dev/null ||
    die "bootstrap token denial NOT confirmed; inspect client state before retry"
  check_management
  say "bootstrap disabled; prior tokens may persist until expiry; no recovery secret or client deleted"
}

case "$step" in
  migrate-management) migrate_management ;;
  check-management) check_management ;;
  retire-bootstrap) retire_bootstrap ;;
  mail-delivery) mail_delivery ;;
  bootstrap-delivery) bootstrap_delivery ;;
  bootstrap-regrant) bootstrap_regrant ;;
  management-handoff) management_handoff ;;
  console-handoff) console_handoff ;;
  master-events) master_events ;;
  master-frontend) master_frontend ;;
  master-admin-enroll | master-admin-activate)
    # shellcheck source-path=SCRIPTDIR source=master-emergency-admin.sh
    . "$(dirname "$0")/master-emergency-admin.sh"
    master_emergency_admin ;;
  profile-schema | profile-schema-bootstrap) profile_schema ;;
  staff-status | staff-invite) staff ;;
  connector-token-check | connector-token-sync)
    [ ! -f "$MANAGED_STATE" ] || die "the single-host token job is withdrawn; use a reviewed two-node rotation"
    connector-token-sync ;;
  postgres-prepare) postgres_playbook prepare ;;
  postgres-cutover) postgres_playbook cutover ;;
  *) "$step" ;;
esac
