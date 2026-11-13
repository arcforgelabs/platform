#!/usr/bin/env bash
# Set up one Arc Forge YubiKey 5 on workstation-01-x-forge (Ubuntu 24.04):
# an age recipient for SOPS and the OpenBao init (platform#25), and a FIDO2
# SSH key. Run it once per key, with only that key plugged in.
#
#   scripts/yubikey-setup.sh install          # full setup; uses sudo
#   scripts/yubikey-setup.sh install-age      # age only; no sudo
#   scripts/yubikey-setup.sh key keychain     # then once per key
#   scripts/yubikey-setup.sh key safe
#   scripts/yubikey-setup.sh key offsite
#   scripts/yubikey-setup.sh status           # which recipients exist
#
# PINs: ykman, age-plugin-yubikey and ssh-keygen ask for them on the terminal.
# This script never reads, echoes, stores or logs a PIN, PUK or management key.
# It writes only public material: the age recipient (with the key's serial
# number) to secrets/age-recipients/, and the SSH public key to ~/.ssh.
set -euo pipefail

# age-plugin-yubikey v0.5.0 (released 2024-08-04) is the newest release with a
# Linux binary; v0.5.1 ships macOS and Windows builds only. The release
# publishes no checksum, so this SHA-256 was taken from the GitHub release
# asset on 2026-10-14 (trust on first use, two identical fetches).
AGE_PLUGIN_VERSION=0.5.0
AGE_PLUGIN_SHA256=019b35a13fc81be56d73d0723db0a2082fbd04c936c2c6836381111f7f51b2c3
AGE_PLUGIN_URL="https://github.com/str4d/age-plugin-yubikey/releases/download/v${AGE_PLUGIN_VERSION}/age-plugin-yubikey-v${AGE_PLUGIN_VERSION}-x86_64-linux.tar.gz"
# From the Ubuntu 24.04 (noble) archive. Tested candidates on 2026-10-14:
# yubikey-manager 5.2.1-1, fido2-tools 1.14.0-1build3, pcscd 2.0.3-1build1.
# They are not pinned to an exact package version, so that security updates
# still apply; `install` prints what it installed.
APT_PACKAGES=(yubikey-manager fido2-tools pcscd)

# GitHub release asset digest, checked on 2026-11-13.
AGE_VERSION=1.3.2
AGE_SHA256=cbe24006683f8eb669266162894b9a522a1af52f2665fbc63a4bb032ed26ac10
AGE_URL="https://github.com/FiloSottile/age/releases/download/v${AGE_VERSION}/age-v${AGE_VERSION}-linux-amd64.tar.gz"

KEY_NAMES=(keychain safe offsite)
AGE_SLOT=1 # first retired PIV slot (82), as age-plugin-yubikey numbers them
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RECIPIENTS="$REPO/secrets/age-recipients"
# age-plugin-yubikey recipients are bech32: the prefix, then the data charset.
RECIPIENT_RE='^age1yubikey1[02-9ac-hj-np-z]+$'

die() { echo "yubikey-setup: $*" >&2; exit 1; }
say() { printf '\n==> %s\n' "$*"; }
usage() { sed -n '2,15p' "$0" >&2; exit 2; }

need() {
  local tool
  for tool in "$@"; do
    command -v "$tool" >/dev/null || die "$tool is missing; run: $0 install"
  done
}

cmd_install_age() (
  [ "$(id -u)" != 0 ] || die "run as your own user, not root"
  [ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || die "the pinned age binary is Linux x86_64 only"
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  curl -fsSL --proto '=https' -o "$tmp/age.tar.gz" "$AGE_URL"
  echo "$AGE_SHA256  $tmp/age.tar.gz" | sha256sum -c --quiet - ||
    die "checksum mismatch for $AGE_URL; nothing was installed"
  tar -xzf "$tmp/age.tar.gz" -C "$tmp" age/age
  [ "$("$tmp/age/age" --version)" = "v$AGE_VERSION" ] || die "unexpected age version"
  mkdir -p "$HOME/.local/bin"
  install -m 0755 "$tmp/age/age" "$HOME/.local/bin/age"
  "$HOME/.local/bin/age" --version
)

cmd_install() {
  cmd_install_age
  [ "$(uname -m)" = x86_64 ] || die "the pinned age-plugin-yubikey binary is x86_64 only"
  say "Installing ${APT_PACKAGES[*]} from apt (sudo)"
  sudo apt-get update
  sudo apt-get install -y "${APT_PACKAGES[@]}"
  sudo systemctl enable --now pcscd.socket

  if command -v age-plugin-yubikey >/dev/null &&
    [ "$(age-plugin-yubikey --version)" = "age-plugin-yubikey $AGE_PLUGIN_VERSION" ]; then
    say "age-plugin-yubikey $AGE_PLUGIN_VERSION is already installed"
  else
    say "Installing age-plugin-yubikey $AGE_PLUGIN_VERSION"
    local tmp
    tmp="$(mktemp -d)"
    # shellcheck disable=SC2064 # expand $tmp now, while it is set
    trap "rm -rf '$tmp'" EXIT
    curl -fsSL --proto '=https' -o "$tmp/plugin.tar.gz" "$AGE_PLUGIN_URL"
    echo "$AGE_PLUGIN_SHA256  $tmp/plugin.tar.gz" | sha256sum -c --quiet - ||
      die "checksum mismatch for $AGE_PLUGIN_URL; nothing was installed"
    tar -xzf "$tmp/plugin.tar.gz" -C "$tmp"
    sudo install -m 0755 -o root -g root "$tmp/age-plugin-yubikey/age-plugin-yubikey" /usr/local/bin/
  fi

  say "Installed versions"
  dpkg-query -W "${APT_PACKAGES[@]}"
  ykman --version
  age-plugin-yubikey --version
  "$HOME/.local/bin/age" --version
}

# Print the serial number of the one YubiKey that is plugged in.
one_serial() {
  local serials
  serials="$(ykman list --serials)"
  case "$(printf '%s' "$serials" | grep -c .)" in
    1) printf '%s\n' "$serials" ;;
    0) die "no YubiKey found; plug in one key" ;;
    *) die "more than one YubiKey is plugged in; plug in only the key to set up" ;;
  esac
}

check_model() {
  local serial="$1" info
  info="$(ykman --device "$serial" info)"
  printf '%s\n' "$info"
  grep -Eq '^Device type:[[:space:]]+YubiKey 5' <<<"$info" ||
    die "key $serial is not a YubiKey 5 series key"
  grep -Eq '^PIV[[:space:]]+Enabled' <<<"$info" ||
    die "PIV is not enabled over USB on key $serial"
  grep -Eq '^FIDO2[[:space:]]+Enabled' <<<"$info" ||
    die "FIDO2 is not enabled over USB on key $serial"
}

setup_fido_pin() {
  local serial="$1"
  if ykman --device "$serial" fido info | grep -Eqi '^PIN( is)?:?[[:space:]]+not set'; then
    say "FIDO2: set a PIN. ykman asks for it twice. Use 6 to 63 characters."
    ykman --device "$serial" fido access change-pin
  else
    say "FIDO2: a PIN is already set; leaving it"
  fi
}

setup_piv() {
  local serial="$1" info
  info="$(ykman --device "$serial" piv info)"
  if grep -qi 'default PIN' <<<"$info"; then
    say "PIV: change the PIN. The current PIN is the factory default 123456. Use 6 to 8 characters."
    ykman --device "$serial" piv access change-pin
  else
    say "PIV: the PIN is not the default; leaving it"
  fi
  if grep -qi 'default PUK' <<<"$info"; then
    say "PIV: change the PUK. The current PUK is the factory default 12345678. Use 6 to 8 characters."
    ykman --device "$serial" piv access change-puk
  else
    say "PIV: the PUK is not the default; leaving it"
  fi
  if grep -qi 'protected by PIN' <<<"$info"; then
    say "PIV: the management key is already random and protected by the PIN"
  else
    say "PIV: replace the management key with a random one, protected by the PIN."
    echo "If ykman asks for the current management key, press Enter for the default. It asks for the PIV PIN."
    ykman --device "$serial" piv access change-management-key --generate --protect
  fi
}

setup_age() {
  local serial="$1" name="$2" out="$RECIPIENTS/yubikey-$2.txt" generated recipient
  if [ -e "$out" ]; then
    say "age: $out exists; not generating again"
    return
  fi
  say "age: generating the identity in PIV slot $AGE_SLOT. Enter the PIV PIN, then touch the key."
  # stdout is the identity file: comments, the recipient and the identity
  # stub. The stub is not secret (serial, slot and a key tag) but is not kept;
  # `age-plugin-yubikey --identity` rebuilds it from the key when needed.
  generated="$(age-plugin-yubikey --generate --serial "$serial" --slot "$AGE_SLOT" \
    --pin-policy once --touch-policy always --name "arcforge-$name")"
  recipient="$(grep -Eo 'age1yubikey1[02-9ac-hj-np-z]+' <<<"$generated" | head -n 1 || true)"
  generated=
  [[ "$recipient" =~ $RECIPIENT_RE ]] || die "age-plugin-yubikey did not print a recipient"
  mkdir -p "$RECIPIENTS"
  {
    echo "# Arc Forge YubiKey \"$name\", serial $serial, PIV slot $AGE_SLOT (retired slot 82)."
    echo "# Name arcforge-$name; PIN policy once; touch policy always; made $(date +%F)."
    echo "# Public age recipient only. See README.md in this folder."
    echo "$recipient"
  } >"$out"
  say "age: wrote $out"
}

setup_ssh() {
  local name="$1" id="arc-$1-yk" file
  file="$HOME/.ssh/$id"
  if [ -e "$file" ]; then
    say "SSH: $file exists; not generating again"
  else
    say "SSH: making the resident FIDO2 key $id. Enter the FIDO2 PIN and touch the key."
    echo "ssh-keygen also asks for a passphrase for the handle file. Press Enter for none:"
    echo "the handle is useless without the key, and 'ssh-keygen -K' can rebuild it."
    mkdir -p "$HOME/.ssh"
    chmod 700 "$HOME/.ssh"
    ssh-keygen -t ed25519-sk -O resident -O verify-required \
      -O "application=ssh:$id" -C "$id" -f "$file"
  fi
  say "SSH public key ($file.pub)"
  cat "$file.pub"
}

cmd_key() {
  local name="${1:-}"
  [[ " ${KEY_NAMES[*]} " == *" $name "* ]] || die "name must be one of: ${KEY_NAMES[*]}"
  [ "$(id -u)" != 0 ] || die "run as your own user, not root"
  need ykman age-plugin-yubikey ssh-keygen
  local serial
  serial="$(one_serial)"
  say "Setting up key \"$name\" (serial $serial)"
  check_model "$serial"
  setup_fido_pin "$serial"
  setup_piv "$serial"
  setup_age "$serial" "$name"
  setup_ssh "$name"
  cat <<EOF

==> Done with "$name" (serial $serial). Next steps:
  1. Label the key "$name". Unplug it before you set up the next key.
  2. Check all recipients:  $0 status
  3. When all three are done, commit secrets/age-recipients/ in one pull request.
  4. Enrol arc-$name-yk.pub on hosts as infrastructure docs/security/ssh-keys.md says.
  5. Sign-in enrolment (Google, GitHub, Bitwarden, Cloudflare, Linode, Stripe)
     happens from the live USB in Security 11 (platform#12), not here.
  6. A paper key for the OpenBao recovery kit only (self-hosted) comes later,
     once the offsite place for the printed copy is planned (platform#193).
EOF
}

cmd_status() {
  local name file recipients missing=0 bad=0
  local can_encrypt=0
  command -v age >/dev/null && command -v age-plugin-yubikey >/dev/null && can_encrypt=1
  for name in "${KEY_NAMES[@]}"; do
    file="$RECIPIENTS/yubikey-$name.txt"
    if [ ! -f "$file" ]; then
      printf '%-9s missing\n' "$name"
      missing=$((missing + 1))
      continue
    fi
    recipients="$(grep -Ev '^[[:space:]]*(#|$)' "$file" || true)"
    if [ "$(printf '%s' "$recipients" | grep -c .)" != 1 ] || ! [[ "$recipients" =~ $RECIPIENT_RE ]]; then
      printf '%-9s BAD: expected one age1yubikey1 recipient line in %s\n' "$name" "$file"
      bad=$((bad + 1))
    elif [ "$can_encrypt" = 1 ] && ! printf 'status check' | age -e -r "$recipients" >/dev/null 2>&1; then
      printf '%-9s BAD: age cannot encrypt to %s\n' "$name" "$recipients"
      bad=$((bad + 1))
    else
      printf '%-9s ok   %s (%s)\n' "$name" "$recipients" \
        "$(grep -Eo 'serial [0-9]+' "$file" | head -n 1 || echo 'serial unknown')"
    fi
  done
  if [ "$can_encrypt" = 1 ]; then
    echo "Checked by encrypting a test string with age and age-plugin-yubikey."
  else
    echo "Checked the recipient format only; install age and age-plugin-yubikey for an encryption test."
  fi
  [ "$bad" = 0 ] || return 1
  [ "$missing" = 0 ] || echo "$missing of ${#KEY_NAMES[@]} recipients are missing."
}

case "${1:-}" in
  install) [ $# = 1 ] || usage; cmd_install ;;
  install-age) [ $# = 1 ] || usage; cmd_install_age ;;
  key) [ $# = 2 ] || usage; cmd_key "$2" ;;
  status) [ $# = 1 ] || usage; cmd_status ;;
  *) usage ;;
esac
