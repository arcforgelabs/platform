#!/usr/bin/env bash
# ok and bad always succeed, so A && bad || ok is safe here.
# shellcheck disable=SC2015
# Test that the OpenBao scripts reuse the gateway's SOPS key and never make
# one (need_gateway_key in lib.sh). Runs on any machine with age-keygen, as
# any user; it works in a throwaway folder that is deleted on exit.
#
#   scripts/openbao/test-gateway-key.sh
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_tools age-keygen

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
GATEWAY_KEY_OWNER="$(id -u)"
export GATEWAY_KEY_OWNER
lib="$REPO/scripts/openbao/lib.sh"

pass=0 fail=0
ok() { pass=$((pass + 1)); say "PASS: $*"; }
bad() { fail=$((fail + 1)); say "FAIL: $*"; }

# Run need_gateway_key in a child shell with the key at $1.
run() {
  SOPS_AGE_KEY_FILE="$1" bash -c '. "$1"; need_gateway_key' _ "$lib" 2>&1
}

# 1. Missing key: stop, and make nothing.
install -d -m 0700 "$work/sops"
if out="$(run "$work/sops/platform.agekey")"; then
  bad "missing key was accepted: $out"
elif [ -e "$work/sops/platform.agekey" ]; then
  bad "a key was made"
else
  ok "missing key: stops and makes none ($out)"
fi

# 2. Existing key: reused unchanged, and only the public recipient printed.
(umask 077 && age-keygen -o "$work/sops/platform.agekey" 2>/dev/null)
before="$(sha256sum <"$work/sops/platform.agekey")"
recipient="$(age-keygen -y "$work/sops/platform.agekey")"
if out="$(run "$work/sops/platform.agekey")" &&
  [ "$out" = "platform recipient (public): $recipient" ] &&
  [ "$(sha256sum <"$work/sops/platform.agekey")" = "$before" ]; then
  ok "existing key: reused unchanged, prints the recipient only"
else
  bad "existing key: $out"
fi
grep -q AGE-SECRET-KEY <<<"$out" && bad "the private key was printed" || ok "the private key is not printed"

# 3. Wrong mode on the key, then on its folder: stop.
chmod 0644 "$work/sops/platform.agekey"
run "$work/sops/platform.agekey" >/dev/null && bad "key mode 0644 was accepted" || ok "key mode 0644 refused"
chmod 0600 "$work/sops/platform.agekey"
chmod 0755 "$work/sops"
run "$work/sops/platform.agekey" >/dev/null && bad "folder mode 0755 was accepted" || ok "folder mode 0755 refused"
chmod 0700 "$work/sops"

# 4. A symlink in place of the key: stop.
install -d -m 0700 "$work/link"
ln -s "$work/sops/platform.agekey" "$work/link/platform.agekey"
run "$work/link/platform.agekey" >/dev/null && bad "a symlinked key was accepted" || ok "symlinked key refused"

# 5. gateway-bootstrap.sh calls the check and has no key-making code left.
boot="$REPO/scripts/openbao/gateway-bootstrap.sh"
grep -q '^need_gateway_key$' "$boot" && ok "gateway-bootstrap.sh calls need_gateway_key" || bad "gateway-bootstrap.sh does not call need_gateway_key"
makers="$(grep -El 'age-keygen +-o' "$REPO"/scripts/openbao/*.sh | grep -v /test-gateway-key.sh || true)"
[ -n "$makers" ] && bad "a script in scripts/openbao makes an age key" || ok "no script in scripts/openbao makes an age key"

say "$pass passed, $fail failed"
[ "$fail" = 0 ]
