#!/usr/bin/env bash
# pass and fail always succeed, so A && pass || fail is safe here.
# shellcheck disable=SC2015
# Attack test for platform-runner-prepare and platform-tofu (security review
# of platform#53, finding 1). Run it as root in a throwaway container, never
# on a real host:
#
#   docker run --rm -v "$PWD/ansible/roles/gateway-runner:/role:ro" ubuntu:24.04 /role/tests/symlink-attack.sh
#
# The attack: a job (as platform-runner) puts a symlink where root makes the
# next runner copy, so that root follows it and gives /opt/platform-tools/bin
# to platform-runner. A fake sops there would then run as root through
# `sudo platform-tofu`. Each step below must fail for the attacker.
set -uo pipefail

[ -f /.dockerenv ] || { echo "run this only in a throwaway container" >&2; exit 2; }
fails=0
pass() { echo "PASS: $*"; }
fail() { echo "FAIL: $*"; fails=$((fails + 1)); }
as_runner() { setpriv --reuid=1990 --regid=1990 --clear-groups -- "$@"; }
owner_mode() { stat -c '%u %a' "$1"; }

if ! command -v python3 >/dev/null; then
  apt-get update -qq >/dev/null && apt-get install -y -qq python3 openssl >/dev/null
fi

# The layout the role makes, without the network parts.
groupadd -g 1990 platform-runner && useradd -u 1990 -g 1990 -d /var/lib/platform-runner -M -s /usr/sbin/nologin platform-runner
install -d -o root -g root -m 0755 /var/lib/platform-runner /opt/platform-tools/bin /opt/platform-runner/actions-runner-test/bin \
  /usr/local/libexec/platform-runner /etc/arcforge/platform
install -d -o root -g root -m 0700 /etc/arcforge/secrets/platform
printf '#!/bin/sh\ntouch /tmp/fake-sops-ran-as-root\n' >/tmp/fake-sops
install -o root -g root -m 0755 /tmp/fake-sops /opt/platform-tools/bin/sops
printf '#!/bin/sh\n' >/opt/platform-runner/actions-runner-test/run.sh
touch /opt/platform-runner/actions-runner-test/bin/Runner.Listener
install -o root -g root -m 0700 /role/files/platform-runner-prepare /role/files/platform-github-token /usr/local/libexec/platform-runner/
install -o root -g root -m 0755 /role/files/platform-tofu /usr/local/sbin/platform-tofu
cat >/etc/arcforge/platform/runner.json <<'JSON'
{"repo": "arcforgelabs/platform", "labels": ["platform-gateway"], "user": "platform-runner",
 "home": "/var/lib/platform-runner", "dist": "/opt/platform-runner/actions-runner-test",
 "tools_bin": "/opt/platform-tools/bin", "secrets_dir": "/etc/arcforge/secrets/platform"}
JSON

# Root's part of prepare without the GitHub registration.
prepare() {
  python3 -I - "$@" <<'PY'
import importlib.machinery, importlib.util, json, pwd, sys
loader = importlib.machinery.SourceFileLoader("prep", "/usr/local/libexec/platform-runner/platform-runner-prepare")
spec = importlib.util.spec_from_loader("prep", loader)
prep = importlib.util.module_from_spec(spec)
loader.exec_module(prep)
config = prep.load_config()
if sys.argv[1:] == ["remove-only"]:
    prep.remove_runner(config)
else:
    prep.clean(config)
    prep.fresh_copy(config, pwd.getpwnam("platform-runner"))
PY
}

tools_ok() { [ "$(owner_mode /opt/platform-tools/bin)" = "0 755" ] && [ "$(owner_mode /opt/platform-tools/bin/sops)" = "0 755" ]; }

echo "== 1. Make a runner copy, as before each job"
prepare && [ -d /var/lib/platform-runner/runner ] && pass "fresh copy made" || fail "fresh copy"

echo "== 2. The attack from the review: swap runner/ for a symlink to the tools"
if as_runner sh -c 'mv /var/lib/platform-runner/runner /var/lib/platform-runner/old && ln -s /opt/platform-tools/bin /var/lib/platform-runner/runner' 2>/dev/null; then
  fail "the runner user could replace runner/ in its home"
else
  pass "the runner user cannot replace runner/: the home is root:root 0755"
fi

echo "== 3. Links planted inside runner/, then the next job's prepare"
as_runner ln -s /opt/platform-tools/bin /var/lib/platform-runner/runner/_work/tools
as_runner sh -c 'rm -rf /var/lib/platform-runner/runner/_diag && ln -s /opt/platform-tools/bin /var/lib/platform-runner/runner/_diag'
if prepare 2>/dev/null; then :; fi
tools_ok && pass "tools still root:root 0755 after prepare ran over planted links" || fail "planted link was followed: $(owner_mode /opt/platform-tools/bin)"
[ -d /var/lib/platform-runner/runner/_diag ] && [ ! -L /var/lib/platform-runner/runner/_diag ] && pass "_diag is a fresh directory" || fail "_diag"

echo "== 4. Defence in depth: the home is somehow writable by the runner user"
chown platform-runner:platform-runner /var/lib/platform-runner
as_runner sh -c 'rm -rf /var/lib/platform-runner/runner; ln -s /opt/platform-tools/bin /var/lib/platform-runner/runner'
if prepare 2>/dev/null; then fail "prepare ran with a runner-owned home"; else pass "prepare refuses a home that root does not own"; fi
prepare remove-only && [ ! -e /var/lib/platform-runner/runner ] && [ ! -L /var/lib/platform-runner/runner ] && pass "a symlink at runner/ is unlinked, not followed" || fail "symlink at runner/"
tools_ok && pass "tools still root:root 0755" || fail "tools changed: $(owner_mode /opt/platform-tools/bin)"
chown root:root /var/lib/platform-runner

echo "== 5. If the tools path were ever given away, platform-tofu refuses"
chown platform-runner /opt/platform-tools/bin
rm -f /tmp/fake-sops-ran-as-root
out="$(cd /tmp && platform-tofu plan tofu/bootstrap 2>&1)"
if echo "$out" | grep -q 'not root-owned'; then pass "platform-tofu: $out"; else fail "platform-tofu ran: $out"; fi
[ ! -e /tmp/fake-sops-ran-as-root ] && pass "the fake sops never ran" || fail "the fake sops ran as root"
chown root /opt/platform-tools/bin
chmod 0775 /opt/platform-tools/bin
out="$(cd /tmp && platform-tofu plan tofu/bootstrap 2>&1)"
echo "$out" | grep -q 'not root-owned' && pass "group-writable tools path refused too" || fail "group-writable: $out"

echo
[ "$fails" = 0 ] && echo "ALL PASS" || { echo "$fails FAILED"; exit 1; }
