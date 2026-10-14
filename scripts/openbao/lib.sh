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
GATEWAY_CERT=/etc/arcforge/secrets/openbao/gateway-client.crt
GATEWAY_KEY=/etc/arcforge/secrets/openbao/gateway-client.key
OPENBAO_HOST="${OPENBAO_HOST:-prod-forge-openbao}"

say() { printf '%s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

need_root() { [ "$(id -u)" = 0 ] || die "run as root on prod-forge-gateway"; }

need_tools() {
  local t
  for t in "$@"; do command -v "$t" >/dev/null || die "missing tool: $t (pinned in versions.yaml once GitOps 1 lands)"; done
}

# The four people recipients: three YubiKeys and the paper key, one public
# age recipient per file in secrets/age-recipients/ (see its README.md).
RECIPIENT_FILES=(yubikey-keychain yubikey-safe yubikey-offsite paper)

# Print the four recipients, comma-separated. Stop if a file is missing or
# does not hold exactly one recipient line.
kit_recipients() {
  local name file line out=()
  for name in "${RECIPIENT_FILES[@]}"; do
    file="$REPO/secrets/age-recipients/$name.txt"
    [ -f "$file" ] || die "missing recipient $file"
    line="$(grep -Ev '^[[:space:]]*(#|$)' "$file" || true)"
    [ "$(printf '%s\n' "$line" | grep -c .)" = 1 ] || die "$file must hold one recipient line"
    [[ "$line" =~ ^age1[0-9a-z]+$ ]] || die "$file does not hold an age recipient"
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
open_pr() {
  local branch="$1" title="$2" body="$3"
  shift 3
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
