# shellcheck shell=bash
# Shared helpers for scripts/openbao/*.sh. Source it; do not run it.
# Rule for every script here: print names, ids, sizes and fingerprints only,
# never a secret value. Secrets move through pipes and root-only files.

set -euo pipefail
umask 077

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SOPS_AGE_KEY_FILE="${SOPS_AGE_KEY_FILE:-/etc/arcforge/secrets/sops/platform.agekey}"
export SOPS_AGE_KEY_FILE
# sops finds .sops.yaml from the working directory.
cd "$REPO"
GATEWAY_CERT="${GATEWAY_CERT:-/etc/arcforge/secrets/openbao/gateway-client.crt}"
GATEWAY_KEY="${GATEWAY_KEY:-/etc/arcforge/secrets/openbao/gateway-client.key}"
RECOVERY_COPY_DIR="${RECOVERY_COPY_DIR:-/var/lib/arcforge/recovery-kit}"
OPENBAO_HOST="${OPENBAO_HOST:-prod-forge-openbao}"

say() { printf '%s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

# Both setup commands must agree on the single reviewed RoboForge record.
# An absent record leaves this optional machine disabled. Never pick a winner.
roboforge_enrolled() {
  local hosts="$REPO/hosts" folder pin candidate selected=
  [ ! -L "$hosts" ] || die "linked enrollment root"
  for folder in "$hosts"/roboforge "$hosts"/prod-gw-??????-01; do
    if [ "$folder" != "$hosts/roboforge" ]; then
      pin="$(printf '%s' "${folder##*/}" | sha256sum)" || die "cannot check enrollment directory"
      [ "${pin%% *}" = cd396a0c84d0c9bf1138d294cff36c18606e194d7f3b534b9b38f0caf87602b7 ] || continue
    fi
    [ ! -L "$folder" ] || die "linked enrollment directory"
    candidate="$folder/operator-enrollment.json"
    [ ! -L "$candidate" ] || die "linked operator enrollment"
    [ -e "$candidate" ] || continue
    [ -z "$selected" ] && [ -f "$candidate" ] && [ "$(stat -c %h "$candidate")" = 1 ] ||
      die "ambiguous or invalid operator enrollment"
    selected="$candidate"
  done
  [ -n "$selected" ] || return 1
  jq -es 'length == 1 and (.[0] | keys == ["gateway_host_key","server_id"] and
    (.server_id | test("^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$")) and
    (.gateway_host_key | test("^ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI[A-P][A-Za-z0-9+/]{42}$")))' \
    <"$selected" >/dev/null 2>&1 || die "invalid operator enrollment"
}

need_root() { [ "$(id -u)" = 0 ] || die "run as root on prod-forge-gateway"; }

need_tools() {
  local t
  for t in "$@"; do command -v "$t" >/dev/null || die "missing tool: $t (pinned in versions.yaml once GitOps 1 lands)"; done
}

# The gateway's SOPS key is made once, by hand, with the gateway-runner
# role's age-keygen (ansible/roles/gateway-runner/README.md, "The gateway's
# SOPS key"). Scripts here reuse it and never make a new one: a second key
# would leave every file encrypted to the first one unreadable on this host.
# Stop unless it is a regular file, root-owned 0600, in a root-owned 0700
# folder. Then print its public recipient only.
GATEWAY_KEY_OWNER="${GATEWAY_KEY_OWNER:-0}"
need_gateway_key() {
  local key="$SOPS_AGE_KEY_FILE" dir
  dir="$(dirname "$key")"
  if [ -L "$key" ] || [ ! -f "$key" ]; then
    die "no gateway SOPS key at $key; make it once as ansible/roles/gateway-runner/README.md says (this script never makes one)"
  fi
  if [ -L "$dir" ] || [ "$(stat -c '%u %a' "$dir")" != "$GATEWAY_KEY_OWNER 700" ]; then
    die "$dir must be a root-owned 0700 folder"
  fi
  [ "$(stat -c '%u %a' "$key")" = "$GATEWAY_KEY_OWNER 600" ] ||
    die "$key must be root-owned 0600"
  say "platform recipient (public): $(age-keygen -y "$key")"
}

# The people recipients, one public age recipient per file in
# secrets/age-recipients/ (see its README.md). The three YubiKeys are
# required. OpenBao is self-hosted, so a paper key is allowed for its
# recovery kit only (Samuel, 26 Oct 2026): paper.txt, added
# once the offsite place for the printed copy is planned. Until then the
# kit goes to the YubiKeys alone.
RECIPIENT_FILES=(yubikey-keychain yubikey-safe yubikey-offsite)
PAPER_FILE=paper

# Print the recipients, comma-separated. Stop if a YubiKey file is missing,
# or any file does not hold exactly one recipient line of the right kind.
kit_recipients() {
  local name file line out=()
  for name in "${RECIPIENT_FILES[@]}" "$PAPER_FILE"; do
    file="$REPO/secrets/age-recipients/$name.txt"
    if [ ! -f "$file" ]; then
      [ "$name" = "$PAPER_FILE" ] && continue
      die "missing recipient $file"
    fi
    line="$(grep -Ev '^[[:space:]]*(#|$)' "$file" || true)"
    [ "$(printf '%s\n' "$line" | grep -c .)" = 1 ] || die "$file must hold one recipient line"
    if [ "$name" = "$PAPER_FILE" ]; then
      [[ "$line" =~ ^age1[0-9a-z]+$ && ! "$line" =~ ^age1yubikey1 ]] || die "$file does not hold a plain age recipient"
    else
      [[ "$line" =~ ^age1yubikey1[0-9a-z]+$ ]] || die "$file does not hold a YubiKey age recipient"
    fi
    out+=("$line")
  done
  local IFS=,
  printf '%s' "${out[*]}"
}

# .sops.yaml must hold real keys, and every people recipient, before a
# bootstrap secret is encrypted.
need_recipients() {
  local r
  if grep -q 'REPLACE_ME_' "$REPO/.sops.yaml"; then
    die "$(grep -o 'REPLACE_ME_[a-z_]*' "$REPO/.sops.yaml" | sort -u | tr '\n' ' ')still placeholders in .sops.yaml"
  fi
  for r in $(kit_recipients | tr ',' ' '); do
    grep -q "$r" "$REPO/.sops.yaml" || die ".sops.yaml lacks recipient $r from secrets/age-recipients/"
  done
}

# OpenBao's address over the tailnet, from the gateway's own MagicDNS suffix.
bao_addr() {
  local host="${1:-$OPENBAO_HOST}" suffix
  suffix="$(tailscale status --json | jq -r .MagicDNSSuffix)"
  if [ -z "$suffix" ] || [ "$suffix" = null ]; then die "no MagicDNS suffix; is tailscale up?"; fi
  printf 'https://%s.%s:8200' "$host" "$suffix"
}

# The Raft voters. A client that reads or writes data may use any of them:
# a standby sends a write on to the leader (OpenBao request forwarding, on by
# default). Steps that act on one node (init, seal, Raft repair) use bao_addr.
OPENBAO_NODES="${OPENBAO_NODES:-$OPENBAO_HOST prod-forge-openbao-2 prod-forge-openbao-3 prod-forge-openbao-4 prod-forge-openbao-5}"

# The address of a healthy voter: the active node if one answers, else the
# first unsealed standby. sys/health answers 200 on the active node and 429 on
# an unsealed standby; a sealed, uninitialised or unreachable node is skipped.
# OPENBAO_ADDRS (space-separated URLs) replaces the node list, for local tests.
bao_any_addr() {
  local addrs=() a code standby="" first
  if [ -n "${OPENBAO_ADDRS:-}" ]; then
    read -r -a addrs <<<"$OPENBAO_ADDRS"
  else
    # bao_addr dies in a subshell, so check its result once before the loop.
    first="$(bao_addr "${OPENBAO_NODES%% *}")" || exit 1
    for a in $OPENBAO_NODES; do addrs+=("${first/${OPENBAO_NODES%% *}/$a}"); done
  fi
  for a in "${addrs[@]}"; do
    code="$(curl --silent --output /dev/null --write-out '%{http_code}' --max-time 5 \
      ${BAO_CACERT:+--cacert "$BAO_CACERT"} "$a/v1/sys/health" || true)"
    if [ "$code" = 200 ]; then printf '%s' "$a"; return 0; fi
    if [ "$code" = 429 ] && [ -z "$standby" ]; then standby="$a"; fi
  done
  [ -n "$standby" ] || die "no OpenBao voter answers as unsealed (tried: ${addrs[*]}); nothing done"
  printf '%s' "$standby"
}

# Print uninitialised, sealed or unsealed for $BAO_ADDR. Stop with a clear
# message when OpenBao cannot be reached, so "unreachable" is never read as
# "already initialised". bao status exits 0 when unsealed, 2 when sealed and
# 1 on an error.
bao_state() {
  local out rc=0
  out="$(bao status -format=json 2>/dev/null)" || rc=$?
  if [ "$rc" = 1 ] || ! printf '%s' "$out" | jq -e 'has("initialized")' >/dev/null 2>&1; then
    die "cannot reach OpenBao at $BAO_ADDR (tailnet, MagicDNS or TLS); nothing done"
  fi
  if [ "$(printf '%s' "$out" | jq -r .initialized)" = false ]; then
    echo uninitialised
  elif [ "$(printf '%s' "$out" | jq -r .sealed)" = true ]; then
    echo sealed
  else
    echo unsealed
  fi
}

# Wait up to a minute for the static seal to unseal $BAO_ADDR.
wait_unsealed() {
  local _
  for _ in $(seq 30); do
    [ "$(bao_state)" = unsealed ] && return 0
    sleep 2
  done
  return 1
}

# Wait until $BAO_ADDR is the active node (sys/health 200): 60 tries, 0.5 s
# apart, each up to 5 s. Right
# after an unseal a node can be unsealed but not yet active, and a write then
# fails with "local node not active but active cluster node not found".
wait_active() {
  local _ code
  for _ in $(seq 60); do
    code="$(curl --silent --output /dev/null --write-out '%{http_code}' --max-time 5 \
      ${BAO_CACERT:+--cacert "$BAO_CACERT"} "$BAO_ADDR/v1/sys/health" || true)"
    [ "$code" = 200 ] && return 0
    sleep 0.5
  done
  return 1
}

# A Raft snapshot is a gzip tar that holds meta.json, state.bin and a
# checksum file. Check that before anything restores it.
check_snapshot() {
  local f="$1" list name
  [ -s "$f" ] || die "$f is empty"
  [ "$(head -c 2 "$f" | od -An -tx1 | tr -d ' \n')" = 1f8b ] || die "$f is not gzip: not a Raft snapshot"
  list="$(tar -tzf "$f" 2>/dev/null)" || die "$f is not a readable tar archive"
  for name in meta.json state.bin; do
    printf '%s\n' "$list" | grep -qx "$name" || die "$f has no $name: not a Raft snapshot"
  done
  printf '%s\n' "$list" | grep -q '^SHA256SUMS' || die "$f has no checksum file"
}

# Sign in as the gateway (cert auth) and print the token on stdout, for
# capture into a variable only.
gateway_login() {
  bao login -method=cert -token-only \
    -client-cert="$GATEWAY_CERT" -client-key="$GATEWAY_KEY" name=prod-forge-gateway
}

# Encrypt stdin with SOPS into <repo path>. With a third argument, encrypt to
# exactly those age recipients; otherwise to the .sops.yaml creation rule.
sops_encrypt_to() {
  local path="$1" type="$2" age=()
  [ -n "${3:-}" ] && age=(--age "$3")
  mkdir -p "$(dirname "$REPO/$path")"
  sops --encrypt "${age[@]}" --input-type "$type" --output-type "$type" \
    --filename-override "$path" /dev/stdin >"$REPO/$path.tmp"
  [ -s "$REPO/$path.tmp" ] || die "sops wrote nothing for $path"
  mv "$REPO/$path.tmp" "$REPO/$path"
}

# Commit the named repo paths on a new branch and open a pull request when
# this host can push. Otherwise leave them in the checkout and say so.
# Under platform-openbao (no root shell, no git checkout) the files go to
# $PLATFORM_OPENBAO_OUT instead, at their repo paths, for the operator's
# pull request. They are SOPS-encrypted: never pass a plain file here.
open_pr() {
  local branch="$1" title="$2" body="$3" p
  shift 3
  if [ -n "${PLATFORM_OPENBAO_OUT:-}" ]; then
    for p in "$@"; do
      grep -q '"\?sops"\?:\|^sops:' "$REPO/$p" || die "$p is not a SOPS file; not copied"
      # umask 022: lib.sh's 077 would make the new folders root-only.
      (umask 022 && install -D -m 0644 "$REPO/$p" "$PLATFORM_OPENBAO_OUT/$p")
    done
    say "for a pull request ($branch, \"$title\"): $*"
    return 0
  fi
  if ! gh auth status >/dev/null 2>&1; then
    say "not pushed: gh is not signed in here. Files to commit: $*"
    return 0
  fi
  git -C "$REPO" switch -c "$branch"
  git -C "$REPO" add -- "$@"
  git -C "$REPO" commit -q -m "$title" -m "$body"
  git -C "$REPO" push -q -u origin "$branch"
  gh pr create -R arcforgelabs/platform --head "$branch" --title "$title" --body "$body"
}

# The transit unseal box.
UNSEAL_HOST="${UNSEAL_HOST:-prod-forge-openbao-unseal}"
UNSEAL_KEY_NAME=openbao-autounseal

# Root SSH to the unseal box with the OpenBao deploy key. Only the main host
# has an SSH config block on the gateway (gateway-runner defaults).
unseal_ssh() {
  ssh -i /root/.ssh/openbao-deploy -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new \
    "root@$UNSEAL_HOST" "$@"
}

# Run the unseal box's snapshot job once and check that it signed in and
# uploaded. On a failure, print the job's last journal lines: the job prints
# names and sizes only, and bao and curl errors hold no key.
unseal_snapshot_check() {
  local journal line
  unseal_ssh systemctl start openbao-snapshot.service || true
  journal="$(unseal_ssh journalctl -u openbao-snapshot.service -n 20 --no-pager -o cat)"
  if ! grep -q '^login ok' <<<"$journal" || ! grep -q '^uploaded ' <<<"$journal"; then
    say "snapshot job journal on $UNSEAL_HOST:" >&2
    while IFS= read -r line; do say "  $line"; done <<<"$journal" >&2
    grep -q '^login ok' <<<"$journal" || die "snapshot job could not sign in"
    die "snapshot job signed in but did not upload"
  fi
  say "snapshot sign-in and upload: ok"
}

# Unseal $BAO_ADDR with the one key read on stdin (a Shamir share, or with
# "migrate" a recovery key for a seal move). The key goes through a pipe to
# the HTTP API, never in argv. Prints the sealed flag.
unseal_from_stdin() {
  local cacert=() migrate=false
  [ "${1:-}" = migrate ] && migrate=true
  [ -n "${BAO_CACERT:-}" ] && cacert=(--cacert "$BAO_CACERT")
  jq -Rc --argjson m "$migrate" '{key: ., migrate: $m}' | curl -sS --fail "${cacert[@]}" -X PUT --data-binary @- \
    "$BAO_ADDR/v1/sys/unseal" | jq -r .sealed
}

# With a root token on the unseal box: the transit engine, the one key, its
# policy and the main OpenBao's token. Prints the token on stdout, for
# capture into a variable only. Periodic and orphan: the transit seal renews
# it, and no parent token's revoke can take it away.
unseal_configure() {
  wait_active || die "OpenBao at $BAO_ADDR did not become active after the unseal"
  bao secrets enable -path=transit transit >/dev/null
  bao write -f "transit/keys/$UNSEAL_KEY_NAME" type=aes256-gcm96 >/dev/null
  bao read -format=json "transit/keys/$UNSEAL_KEY_NAME" |
    jq -e '.data.exportable == false and .data.deletion_allowed == false' >/dev/null ||
    die "transit key $UNSEAL_KEY_NAME is exportable or deletable"
  bao policy write "$UNSEAL_KEY_NAME" "$REPO/scripts/openbao/unseal-policies/$UNSEAL_KEY_NAME.hcl" >/dev/null
  bao token create -orphan -no-default-policy -policy="$UNSEAL_KEY_NAME" \
    -period=24h -display-name="$UNSEAL_KEY_NAME" -field=token
}
