#!/usr/bin/env bash
# pass and fail always succeed, so A && pass || fail is safe here.
# shellcheck disable=SC2015
# Attack tests for platform-runner-prepare and platform-tofu (security
# reviews of platform#53). Run it as root in a throwaway container, never on a
# real host:
#
#   docker run --rm -v "$PWD/ansible/roles/gateway-runner:/role:ro" ubuntu:24.04 /role/tests/symlink-attack.sh
#
# The attack: a job (as platform-runner) puts a symlink where root makes the
# next runner copy, so that root follows it and gives /opt/platform-tools/bin
# to platform-runner. A fake sops there would then run as root through
# `sudo platform-tofu`. Then: the sudo rule, the plan path (root must never
# read the checkout, and nothing is bound by path), and the apply lock
# directory. Each step below must fail for the attacker.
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
if ! command -v sudo >/dev/null; then
  apt-get install -y -qq sudo >/dev/null 2>&1 || { apt-get update -qq >/dev/null && apt-get install -y -qq sudo >/dev/null; }
fi

# The layout the role makes, without the network parts.
groupadd -g 1990 platform-runner && useradd -u 1990 -g 1990 -d /var/lib/platform-runner -M -s /usr/sbin/nologin platform-runner
install -d -o root -g root -m 0755 /var/lib/platform-runner /opt/platform-tools/bin /opt/platform-runner/actions-runner-test/bin \
  /usr/local/libexec/platform-runner /etc/arcforge/platform
install -d -o root -g root -m 0700 /etc/arcforge/secrets/platform
printf '#!/bin/sh\ntouch /tmp/fake-sops-ran-as-root\necho test-passphrase-0123456789abcdef0123456789\n' >/tmp/fake-sops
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
if grep -q 'not root-owned' <<<"$out"; then pass "platform-tofu: $out"; else fail "platform-tofu ran: $out"; fi
[ ! -e /tmp/fake-sops-ran-as-root ] && pass "the fake sops never ran" || fail "the fake sops ran as root"
chown root /opt/platform-tools/bin
chmod 0775 /opt/platform-tools/bin
out="$(cd /tmp && platform-tofu plan tofu/bootstrap 2>&1)"
grep -q 'not root-owned' <<<"$out" && pass "group-writable tools path refused too" || fail "group-writable: $out"

chmod 0755 /opt/platform-tools/bin

# The rest of the plan path, with systemd-run replaced by a recorder (root-owned,
# so platform-tofu's own PATH check accepts it).
install -d -o root -g root -m 0700 /run/platform-tofu /etc/arcforge/secrets/platform/plan /etc/arcforge/secrets/platform/apply /etc/arcforge/platform/tofu-state
printf 'AWS_ACCESS_KEY_ID=plan-id\n' >/etc/arcforge/secrets/platform/plan/bootstrap.env
printf 'AWS_ACCESS_KEY_ID=apply-id\n' >/etc/arcforge/secrets/platform/apply/bootstrap.env
echo 'passphrase: ENC[test]' >/etc/arcforge/platform/tofu-state/bootstrap.sops.yaml
echo 'localhost 194.195.127.214/32' >/etc/arcforge/platform/ip-deny
printf '#!/bin/sh\nprintf "%%s\\n" "$@" >/tmp/sdrun.args\ncat >/tmp/sdrun.tar\n' >/tmp/fake-systemd-run
install -o root -g root -m 0755 /tmp/fake-systemd-run /usr/local/bin/systemd-run
# The OIDC gate has its own attack test (plan-gate-attack.sh). Here it lets
# every plan through, so the sandbox below is what is tested. Like the real
# gate, it prints the commit for an apply and `checkout` for a plan.
printf '#!/bin/sh\ncat >/dev/null\nif [ "$1" = --apply ]; then echo aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa; else echo checkout; fi\n' >/tmp/allow-gate
install -o root -g root -m 0700 /tmp/allow-gate /usr/local/libexec/platform-runner/platform-plan-gate
# systemctl stand-in: an apply unit is "running" while /tmp/apply-unit-active exists.
# shellcheck disable=SC2016 # the fake script's own variables
printf '#!/bin/sh\n[ "$1" = list-units ] && [ -e /tmp/apply-unit-active ] && echo "platform-apply-tailscale-1-2.service loaded active running"\nexit 0\n' >/tmp/fake-systemctl
install -o root -g root -m 0755 /tmp/fake-systemctl /usr/local/bin/systemctl
install -d -o root -g root -m 0700 /var/lib/platform-tofu
sed -e 's/{{ ansible_managed }}/test/' -e 's/{{ platform_runner_user }}/platform-runner/g' /role/templates/sudoers.j2 >/etc/sudoers.d/platform-runner
chmod 0440 /etc/sudoers.d/platform-runner
visudo -cf /etc/sudoers.d/platform-runner >/dev/null && pass "sudo rule parses" || fail "sudo rule does not parse"
prepare  # a fresh runner copy for the next job, as before each start
co=/var/lib/platform-runner/runner/_work/platform/platform
as_runner sh -c "mkdir -p $co/tofu/bootstrap $co/tofu/hidden && echo 'terraform {}' >$co/tofu/bootstrap/main.tf && echo ONLY-THE-RUNNER-OWNER-MAY-READ >$co/tofu/hidden/marker && chmod 0 $co/tofu/hidden && ln -s /etc/arcforge/secrets/platform/plan/bootstrap.env $co/tofu/bootstrap/leak && ln -s /etc/arcforge/secrets/platform $co/tofu/leakdir"
runner_sudo() { (cd "$co" && as_runner env HOME=/var/lib/platform-runner/runner sudo -n "$@"); }

echo "== 6. The sudo rule: plan and apply-merged tofu/<stack> only"
runner_sudo platform-tofu apply tofu/bootstrap aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa >/dev/null 2>&1 && fail "sudo allowed apply" || pass "sudo refuses apply"
runner_sudo platform-tofu tofu tofu/bootstrap aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa version >/dev/null 2>&1 && fail "sudo allowed tofu" || pass "sudo refuses tofu"
runner_sudo platform-tofu plan /etc >/dev/null 2>&1 && fail "sudo allowed plan /etc" || pass "sudo refuses a plan outside tofu/"
runner_sudo platform-tofu apply-merged /etc >/dev/null 2>&1 && fail "sudo allowed apply-merged /etc" || pass "sudo refuses an apply-merged outside tofu/"
runner_sudo platform-tofu new-state-key tofu/bootstrap >/dev/null 2>&1 && fail "sudo allowed new-state-key" || pass "sudo refuses new-state-key"
runner_sudo /bin/sh -c id >/dev/null 2>&1 && fail "sudo allowed a shell" || pass "sudo refuses a shell"
rm -f /tmp/sdrun.args
runner_sudo platform-tofu plan tofu/bootstrap apply >/dev/null 2>&1 && fail "plan with an extra argument ran" || pass "platform-tofu refuses an extra argument after plan"
[ ! -e /tmp/sdrun.args ] && pass "no plan unit was started for it" || fail "a plan unit started for an extra argument"
runner_sudo platform-tofu apply-merged tofu/bootstrap extra >/dev/null 2>&1 && fail "apply-merged with an extra argument ran" || pass "platform-tofu refuses an extra argument after apply-merged"
[ ! -e /tmp/sdrun.args ] && pass "no unit was started for it" || fail "a unit started for an extra argument"

echo "== 7. The plan path: root never reads the checkout, nothing is bound by path"
rm -f /tmp/sdrun.args /tmp/sdrun.tar
runner_sudo platform-tofu plan tofu/bootstrap >/tmp/plan.out 2>&1 || true
if [ -s /tmp/sdrun.args ]; then pass "sudo platform-tofu plan started a plan unit"; else fail "no plan unit: $(cat /tmp/plan.out)"; fi
grep '^BindReadOnlyPaths=' /tmp/sdrun.args | grep -vqx 'BindReadOnlyPaths=/run/systemd/resolve/stub-resolv.conf' && fail "the plan unit binds a checkout path" || pass "no checkout path is bound: no path to race"
grep -q '^RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX$' /tmp/sdrun.args && pass "plan unit: IPv4, IPv6 and Unix sockets only" || fail "plan unit address families"
grep -q '^TemporaryFileSystem=/run:ro$' /tmp/sdrun.args && pass "plan unit: /run is an empty read-only tmpfs" || fail "plan unit: host /run visible"
binds="$(grep '^BindReadOnlyPaths=' /tmp/sdrun.args || true)"
[ "$binds" = "BindReadOnlyPaths=/run/systemd/resolve/stub-resolv.conf" ] && pass "plan unit: only the DNS stub file is bound from /run" || fail "plan unit binds: ${binds//$'\n'/;}"
grep -q '^RuntimeDirectory=' /tmp/sdrun.args && fail "plan unit has a RuntimeDirectory under /run" || pass "plan unit: no RuntimeDirectory"
grep -q '^PrivateTmp=yes$' /tmp/sdrun.args && pass "plan unit: private /tmp" || fail "plan unit: no private /tmp"
grep -q '^IPAddressDeny=127.0.0.0/8 ::1/128 194.195.127.214/32$' /tmp/sdrun.args && pass "plan unit: IPAddressDeny from ip-deny, keywords as prefixes" || fail "plan unit IPAddressDeny: $(grep IPAddressDeny /tmp/sdrun.args)"
# List once into a variable: `tar | grep -q` with pipefail is flaky, because
# grep can exit before tar finishes writing.
listing="$(tar -tvf /tmp/sdrun.tar 2>&1 || true)"
grep -q 'tofu/bootstrap/main.tf' <<<"$listing" && pass "the checkout arrives on stdin" || fail "checkout not in the stream"
if grep -q '^l.*tofu/bootstrap/leak' <<<"$listing"; then
  pass "a planted symlink arrives as a link, not its target"
else
  fail "symlink handling: ${listing//$'\n'/;}"
fi
grep -aq 'plan-id' /tmp/sdrun.tar && fail "a root-only file reached the stream" || pass "no root-only content in the stream"
grep -aq 'ONLY-THE-RUNNER-OWNER-MAY-READ' /tmp/sdrun.tar && fail "root read a directory the runner user cannot" || pass "tar ran as the runner user: a directory it cannot read stays out"

echo "== 7b. apply-merged runs in the same sandbox, with the write keys"
# The gate stub above lets it through; plan-gate-attack.sh tests the gate.
rm -f /tmp/sdrun.args /tmp/sdrun.tar
runner_sudo platform-tofu apply-merged tofu/bootstrap >/tmp/apply.out 2>&1 || true
grep -qx apply /tmp/sdrun.args 2>/dev/null && grep -qx tofu/bootstrap /tmp/sdrun.args && pass "apply-merged started an apply unit" || fail "no apply unit: $(cat /tmp/apply.out)"
for prop in 'DynamicUser=yes' 'InaccessiblePaths=/etc/arcforge' 'TemporaryFileSystem=/run:ro' 'PrivateTmp=yes' 'NoNewPrivileges=yes' \
  'RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX' 'IPAddressDeny=127.0.0.0/8 ::1/128 194.195.127.214/32'; do
  grep -qx "$prop" /tmp/sdrun.args 2>/dev/null && pass "apply unit: $prop" || fail "apply unit lacks $prop"
done
grep -aq 'apply-id' /tmp/sdrun.tar && fail "a write key reached the checkout stream" || pass "no write key in the checkout stream"
[ -e /run/platform-tofu/bootstrap.lock ] && pass "apply-merged takes the stack's host lock" || fail "no lock for apply-merged"
rm -f /run/platform-tofu/bootstrap.lock
touch /tmp/apply-unit-active
rm -f /tmp/sdrun.args
out="$(runner_sudo platform-tofu apply-merged tofu/bootstrap 2>&1)" && fail "apply-merged ran beside a running apply unit" ||
  { grep -q 'an apply unit is still running' <<<"$out" && [ ! -e /tmp/sdrun.args ] && pass "apply-merged refuses while an apply unit still runs" || fail "running unit: $out"; }
rm -f /tmp/apply-unit-active /run/platform-tofu/bootstrap.lock
chmod 0755 /var/lib/platform-tofu
out="$(runner_sudo platform-tofu apply-merged tofu/bootstrap 2>&1)" && fail "apply-merged ran with an open record folder" ||
  { grep -q '/var/lib/platform-tofu must be root:root 0700' <<<"$out" && pass "apply-merged refuses a record folder others can read" || fail "record folder: $out"; }
chmod 0700 /var/lib/platform-tofu
out="$(cd /tmp && platform-tofu apply-merged tofu/bootstrap </dev/null 2>&1)" && fail "root shell ran apply-merged" ||
  { grep -q "apply-merged is the runner's apply" <<<"$out" && pass "apply-merged refuses a root shell" || fail "root apply-merged: $out"; }

echo "== 8. The apply lock directory"
as_runner touch /run/platform-tofu/bootstrap.lock 2>/dev/null && fail "the runner user can create a lock" || pass "the runner user cannot create files in /run/platform-tofu"
touch /tmp/victim && chmod 0644 /tmp/victim
as_runner ln -sf /tmp/victim /run/lock/platform-tofu-bootstrap.lock 2>/dev/null || true
mkdir -p /root/copy/tofu/bootstrap
in_tty() { script -qec "$*" /dev/null; }
chown platform-runner /run/platform-tofu
out="$(cd /root/copy && in_tty platform-tofu tofu tofu/bootstrap aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa version 2>&1)"
grep -q 'must be root:root 0700' <<<"$out" && pass "apply refuses a lock directory root does not own" || fail "lock dir owner: $out"
chown root /run/platform-tofu && rmdir /run/platform-tofu && ln -s /tmp /run/platform-tofu
out="$(cd /root/copy && in_tty platform-tofu tofu tofu/bootstrap aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa version 2>&1)"
grep -q 'missing or not a directory' <<<"$out" && pass "apply refuses a symlinked lock directory" || fail "lock dir symlink: $out"
rm /run/platform-tofu && install -d -o root -g root -m 0700 /run/platform-tofu
(cd /root/copy && in_tty platform-tofu tofu tofu/bootstrap aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa version >/dev/null 2>&1) || true
[ "$(owner_mode /run/platform-tofu/bootstrap.lock 2>/dev/null)" = "0 600" ] && pass "the lock is made in /run/platform-tofu, root 0600" || fail "lock file: $(ls -l /run/platform-tofu)"
[ ! -s /tmp/victim ] && pass "nothing was written through a link planted in /run/lock" || fail "wrote through /run/lock"

echo "== 9. Operator writes require the reviewed commit, not moving main"
# Real shell/helper/extractor, synthetic GitHub and OpenTofu. The unreviewed
# main head differs from the reviewed ancestor; no provider or key is real.
install -m 0700 /role/files/platform-tofu-source /usr/local/libexec/platform-runner/
install -m 0755 /role/files/platform-role-self /usr/local/sbin/
cat >/usr/local/libexec/platform-runner/platform-github-token <<'EOF'
from pathlib import Path

def installation_token(permissions):
    if Path('/tmp/fake-sops-ran-as-root').exists():
        raise RuntimeError('source fetched after credential decryption')
    return 'synthetic'

def github(method, path, token):
    if path.endswith('/git/ref/heads/main'):
        return {'object': {'type': 'commit', 'sha': 'b' * 40}}
    if '/compare/' in path:
        sha = path.split('/compare/')[1].split('...')[0]
        return {'status': 'ahead' if sha == 'a' * 40 else 'diverged'}
    raise RuntimeError('unexpected request')
EOF
cat >/usr/local/libexec/platform-runner/platform-plan-source <<'EOF'
import io
import tarfile

def tarball(repo, token, sha):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:gz') as tar:
        top = 'arcforgelabs-platform-' + sha
        folder = tarfile.TarInfo(top)
        folder.type = tarfile.DIRTYPE
        tar.addfile(folder)
        value = b'echo reviewed >>/tmp/tofu-source-proof' if sha == 'a' * 40 else b'echo unreviewed-main >>/tmp/tofu-source-proof'
        marker = tarfile.TarInfo(top + '/tofu/bootstrap/marker')
        marker.size = len(value)
        tar.addfile(marker, io.BytesIO(value))
    buf.seek(0)
    return buf
EOF
cat >/opt/platform-tools/bin/tofu <<'EOF'
#!/bin/sh
. ./marker
if [ "$1" = show ]; then
  echo '{"resource_changes":[{"address":"test.item","change":{"actions":["delete"]}}]}'
fi
EOF
chmod 0755 /opt/platform-tools/bin/tofu
mkdir -p /tmp/operator-copy/tofu/bootstrap
echo 'echo unsafe-checkout >>/tmp/tofu-source-proof' >/tmp/operator-copy/tofu/bootstrap/marker
reviewed=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
for form in 'apply tofu/bootstrap' 'destroy-target tofu/bootstrap test.item' 'tofu tofu/bootstrap'; do
  for sha in missing main cccccccccccccccccccccccccccccccccccccccc "$reviewed"; do
    rm -f /tmp/fake-sops-ran-as-root /tmp/tofu-source-proof
    args="$form"
    [ "$sha" = missing ] || args="$args $sha"
    [[ "$form" == tofu* ]] && args="$args version"
    (cd /tmp/operator-copy && printf 'no\n' | script -qec "platform-tofu $args" /dev/null) >/tmp/operator-write.out 2>&1 || true
    if [ "$sha" = "$reviewed" ]; then
      if [ -s /tmp/tofu-source-proof ] && ! grep -qv '^reviewed$' /tmp/tofu-source-proof; then
        pass "$form executes only the reviewed ancestor before credentials"
      else
        fail "$form did not execute reviewed source: $(cat /tmp/operator-write.out)"
      fi
    elif [ ! -e /tmp/fake-sops-ran-as-root ] && [ ! -e /tmp/tofu-source-proof ]; then
      pass "$form refuses $sha before credentials or OpenTofu"
    else
      fail "$form accepted $sha: $(cat /tmp/tofu-source-proof 2>/dev/null)"
    fi
  done
done

echo "== 7. new-state-key: any placeholder refuses; there is no paper key or flag"
# shellcheck disable=SC2016 # the fake script's own variables
printf '#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = --config ] && cp "$2" /tmp/sops-config-used; shift; done\necho "passphrase: ENC[test]"\n' >/tmp/fake-sops-enc
install -o root -g root -m 0755 /tmp/fake-sops-enc /opt/platform-tools/bin/sops
install -d -o root -g root -m 0755 /root/sk
# Word splitting is the point: one recipient per line.
# shellcheck disable=SC2086
sops_rules() { # <first list> <second list>, one recipient per line
  printf '# REPLACE_ME_platform in a comment is fine\ncreation_rules:\n  - path_regex: secrets/recovery/.*\\.sops\\.(yaml|json)$\n    age: >-\n'
  printf '      %s\n' $1
  printf '  - path_regex: secrets/.*\\.sops\\.(yaml|json)$\n    age: >-\n'
  printf '      %s\n' $2
}
new_key() { (cd /root/sk && platform-tofu new-state-key "$@" tofu/bootstrap 2>&1); }
sops_rules "age1k1, age1k2, REPLACE_ME_offsite" "age1gw, age1k1, age1k2, REPLACE_ME_offsite" >/root/sk/.sops.yaml
out="$(new_key)" && fail "new-state-key ran with a placeholder recipient" ||
  { grep -q 'REPLACE_ME_offsite' <<<"$out" && pass "a placeholder recipient refuses" || fail "placeholder: $out"; }
out="$(new_key --allow-missing-paper)" && fail "the removed --allow-missing-paper flag was accepted" ||
  pass "the removed --allow-missing-paper flag is refused"
sops_rules "age1k1, age1k2, age1k3" "age1gw, age1k1, age1k2, age1k3" >/root/sk/.sops.yaml
rm -f /tmp/sops-config-used
out="$(new_key)"
grep -q 'passphrase: ENC\[test\]' <<<"$out" && ! grep -q WARNING <<<"$out" && pass "complete recipients: encrypted with no warning" || fail "complete: $out"
cmp -s /tmp/sops-config-used /root/sk/.sops.yaml && pass "sops got the checkout's rules unchanged" || fail "rules given to sops differ"

echo
[ "$fails" = 0 ] && echo "ALL PASS" || { echo "$fails FAILED"; exit 1; }
