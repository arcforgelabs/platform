#!/usr/bin/env bash
# pass and fail always succeed, so A && pass || fail is safe here.
# shellcheck disable=SC2015
# Attack tests for platform-tofu and the operator sudo rule (security reviews
# of platform#53). Run it as root in a throwaway container, never on a real
# host:
#
#   docker run --rm -v "$PWD/ansible/roles/gateway-runner:/role:ro" \
#     --mount type=bind,src=/etc/ssl/certs/ca-certificates.crt,dst=/run/fixture-ca.pem,readonly \
#     ubuntu@sha256:c4a8d5503dfb2a3eb8ab5f807da5bc69a85730fb49b5cfca2330194ebcc41c7b /role/tests/symlink-attack.sh
#
# The attacks: a tools path that another user can write (a fake sops there
# would run as root), the operator sudo rule, the plan path (nothing is bound
# by path, and planted links stay links), and the lock directory. Each step
# below must fail for the attacker.
set -uo pipefail

[ -f /.dockerenv ] || { echo "run this only in a throwaway container" >&2; exit 2; }
fails=0
pass() { echo "PASS: $*"; }
fail() { echo "FAIL: $*"; fails=$((fails + 1)); }
as_op() { setpriv --reuid=1991 --regid=1991 --clear-groups -- "$@"; }
owner_mode() { stat -c '%u %a' "$1"; }

. "$(dirname "${BASH_SOURCE[0]}")/container-dependencies.sh" || exit 2

# The layout the role makes, without the network parts. op is an operator.
groupadd -g 1991 op && useradd -u 1991 -g 1991 -m -s /bin/bash op
install -d -o root -g root -m 0755 /opt/platform-tools/bin /usr/local/libexec/platform-runner /etc/arcforge/platform
install -d -o root -g root -m 0700 /etc/arcforge/secrets/platform
printf '#!/bin/sh\ntouch /tmp/fake-sops-ran-as-root\necho test-passphrase-0123456789abcdef0123456789\n' >/tmp/fake-sops
install -o root -g root -m 0755 /tmp/fake-sops /opt/platform-tools/bin/sops
install -o root -g root -m 0700 /role/files/platform-github-token /usr/local/libexec/platform-runner/
install -o root -g root -m 0755 /role/files/platform-tofu /usr/local/sbin/platform-tofu
cat >/etc/arcforge/platform/runner.json <<'JSON'
{"repo": "arcforgelabs/platform", "secrets_dir": "/etc/arcforge/secrets/platform"}
JSON

echo "== 1. If the tools path were ever given away, platform-tofu refuses"
chown op /opt/platform-tools/bin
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
# systemctl stand-in: an apply unit is "running" while /tmp/apply-unit-active exists.
# shellcheck disable=SC2016 # the fake script's own variables
# The file holds the stack whose unit runs; like systemctl, the fake lists it
# only when it matches a pattern argument.
printf '#!/bin/sh\n[ "$1" = list-units ] && [ -e /tmp/apply-unit-active ] || exit 0\nu="platform-apply-$(cat /tmp/apply-unit-active)-1-2.service"\nfor a; do case "$u" in $a) echo "$u loaded active running" ;; esac; done\nexit 0\n' >/tmp/fake-systemctl
install -o root -g root -m 0755 /tmp/fake-systemctl /usr/local/bin/systemctl
python3 -I - <<'PY2' >/etc/sudoers.d/platform-operators
import jinja2
t = jinja2.Template(open("/role/templates/sudoers-operators.j2").read())
print(t.render(ansible_managed="test", platform_operators=[{"name": "op"}],
               platform_mint_scripts=[{"dest": "mint-token"}]))
PY2
chmod 0440 /etc/sudoers.d/platform-operators
visudo -cf /etc/sudoers.d/platform-operators >/dev/null && pass "operator sudo rule parses" || fail "operator sudo rule does not parse"
co=/home/op/co
as_op sh -c "mkdir -p $co/tofu/bootstrap && echo 'terraform {}' >$co/tofu/bootstrap/main.tf && ln -s /etc/arcforge/secrets/platform/plan/bootstrap.env $co/tofu/bootstrap/leak && ln -s /etc/arcforge/secrets/platform $co/tofu/leakdir"
op_sudo() { (cd "$co" && setpriv --reuid=1991 --regid=1991 --init-groups -- env HOME=/home/op sudo -n "$@" </dev/null); }

echo "== 2. The operator sudo rule: listed modes, tofu/<stack> and the mint scripts only"
op_sudo platform-tofu tofu tofu/bootstrap version >/dev/null 2>&1 && fail "sudo allowed tofu" || pass "sudo refuses tofu"
op_sudo platform-tofu plan /etc >/dev/null 2>&1 && fail "sudo allowed plan /etc" || pass "sudo refuses a plan outside tofu/"
op_sudo platform-tofu apply-merged tofu/bootstrap >/dev/null 2>&1 && fail "sudo allowed the retired apply-merged" || pass "sudo refuses the retired apply-merged"
op_sudo /bin/sh -c id >/dev/null 2>&1 && fail "sudo allowed a shell" || pass "sudo refuses a shell"
rm -f /tmp/sdrun.args
op_sudo platform-tofu plan tofu/bootstrap apply >/dev/null 2>&1 && fail "plan with an extra argument ran" || pass "platform-tofu refuses an extra argument after plan"
[ ! -e /tmp/sdrun.args ] && pass "no plan unit was started for it" || fail "a plan unit started for an extra argument"
(cd /tmp && platform-tofu apply-merged tofu/bootstrap </dev/null >/dev/null 2>&1) && fail "apply-merged ran" || pass "platform-tofu has no apply-merged mode"

echo "== 3. The plan path: nothing is bound by path, links stay links"
rm -f /tmp/sdrun.args /tmp/sdrun.tar
op_sudo platform-tofu plan tofu/bootstrap >/tmp/plan.out 2>&1 || true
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

echo "== 4. The lock directory"
as_op touch /run/platform-tofu/bootstrap.lock 2>/dev/null && fail "an operator can create a lock" || pass "an operator cannot create files in /run/platform-tofu"
touch /tmp/victim && chmod 0644 /tmp/victim
as_op ln -sf /tmp/victim /run/lock/platform-tofu-bootstrap.lock 2>/dev/null || true
mkdir -p /root/copy/tofu/bootstrap
in_tty() { script -qec "$*" /dev/null; }
chown op /run/platform-tofu
out="$(cd /root/copy && in_tty platform-tofu tofu tofu/bootstrap version 2>&1)"
grep -q 'must be root:root 0700' <<<"$out" && pass "apply refuses a lock directory root does not own" || fail "lock dir owner: $out"
chown root /run/platform-tofu && rm -f /run/platform-tofu/gateway-role.lock /run/platform-tofu/gateway-role.intent && rmdir /run/platform-tofu && ln -s /tmp /run/platform-tofu
out="$(cd /root/copy && in_tty platform-tofu tofu tofu/bootstrap version 2>&1)"
grep -q 'missing or not a directory' <<<"$out" && pass "apply refuses a symlinked lock directory" || fail "lock dir symlink: $out"
rm /run/platform-tofu && install -d -o root -g root -m 0700 /run/platform-tofu
(cd /root/copy && in_tty platform-tofu tofu tofu/bootstrap version >/dev/null 2>&1) || true
[ "$(owner_mode /run/platform-tofu/bootstrap.lock 2>/dev/null)" = "0 600" ] && pass "the lock is made in /run/platform-tofu, root 0600" || fail "lock file: $(ls -l /run/platform-tofu)"
[ "$(owner_mode /run/platform-tofu/gateway-role.lock 2>/dev/null)" = "0 600" ] && pass "the gateway role lock is made in /run/platform-tofu, root 0600 (#527)" || fail "role lock file: $(ls -l /run/platform-tofu)"
[ ! -s /tmp/victim ] && pass "nothing was written through a link planted in /run/lock" || fail "wrote through /run/lock"

echo "== 5. A running apply unit blocks writes to its own stack only (#527)"
echo bootstrap >/tmp/apply-unit-active
out="$(cd /root/copy && in_tty platform-tofu tofu tofu/bootstrap version 2>&1)" && fail "tofu ran beside a running apply unit" ||
  { grep -q 'an apply unit for bootstrap is still running' <<<"$out" && pass "tofu refuses while an apply unit of its stack still runs" || fail "running unit: $out"; }
# Units of other stacks, even one whose name starts with this stack's, do not
# block it. Require success and a real tofu call, not only the absence of a
# refusal message, so an unrelated failure cannot pass this check.
# shellcheck disable=SC2016 # the fake script's own variables
printf '#!/bin/sh\necho "$*" >>/tmp/tofu.args\nexit 0\n' >/tmp/fake-tofu
install -o root -g root -m 0755 /tmp/fake-tofu /usr/local/bin/tofu
for other in tailscale bootstrap-extra; do
  echo "$other" >/tmp/apply-unit-active
  rm -f /tmp/tofu.args
  out="$(cd /root/copy && in_tty platform-tofu tofu tofu/bootstrap version 2>&1)"; code=$?
  [ "$code" = 0 ] && [ "$(cat /tmp/tofu.args 2>/dev/null)" = version ] &&
    pass "a $other apply unit does not block tofu/bootstrap" || fail "tofu/bootstrap beside $other ($code): $out"
done
rm -f /tmp/apply-unit-active /run/platform-tofu/bootstrap.lock /usr/local/bin/tofu /tmp/tofu.args

echo "== 6. output: a root script with no terminal gets the outputs, and nothing else reaches tofu (#592)"
# shellcheck disable=SC2016 # the fake script's own variables
printf '#!/bin/sh\necho "$*" >>/tmp/tofu.args\n[ "$1" = output ] && echo "{\\"k\\":{\\"value\\":\\"v\\"}}"\nexit 0\n' >/tmp/fake-tofu
install -o root -g root -m 0755 /tmp/fake-tofu /usr/local/bin/tofu
rm -f /tmp/tofu.args
out="$(cd /root/copy && platform-tofu output tofu/bootstrap </dev/null 2>/dev/null)"
[ "$out" = '{"k":{"value":"v"}}' ] && pass "output works with no terminal" || fail "output with no terminal: $out"
[ "$(cat /tmp/tofu.args 2>/dev/null)" = $'init -input=false -lockfile=readonly -no-color\noutput -json' ] && pass "output runs only init and output -json" || fail "output ran: $(cat /tmp/tofu.args 2>/dev/null)"
out="$(cd /root/copy && platform-tofu tofu tofu/bootstrap output -json </dev/null 2>&1)" && fail "tofu mode ran with no terminal" ||
  { grep -q 'is interactive' <<<"$out" && pass "the tofu mode still needs a terminal" || fail "tofu mode: $out"; }
(cd /root/copy && platform-tofu output tofu/bootstrap extra </dev/null >/dev/null 2>&1) && fail "output with an extra argument ran" || pass "output refuses an extra argument"
# A run that meets a taken stack lock waits in line, says so, then runs.
flock /run/platform-tofu/bootstrap.lock sleep 2 & holder=$!
sleep 0.5
rm -f /tmp/tofu.args
err="$(cd /root/copy && platform-tofu output tofu/bootstrap </dev/null 2>&1 >/dev/null)"; code=$?
wait "$holder"
[ "$code" = 0 ] && grep -q 'waiting: another run on this stack holds' <<<"$err" && grep -q '^got ' <<<"$err" && grep -q 'output -json' /tmp/tofu.args &&
  pass "a run waits for a taken stack lock, then runs" || fail "lock wait ($code): $err"
rm -f /usr/local/bin/tofu /tmp/tofu.args

echo "== 7. list-outputs: an operator reads outputs with each sensitive one hidden, and nothing more (#634)"
# The fake prints what plain `tofu output` prints, and records its arguments
# and which key it got.
# shellcheck disable=SC2016 # the fake script's own variables
printf '#!/bin/sh\nmkdir -p "${TF_DATA_DIR:-.terraform}"\necho "$* key=$AWS_ACCESS_KEY_ID" >>/tmp/tofu.args\n[ "$1" = output ] && printf "ipv4 = \\"203.0.113.5\\"\\nkey = <sensitive>\\n"\nexit 0\n' >/tmp/fake-tofu
install -o root -g root -m 0755 /tmp/fake-tofu /usr/local/bin/tofu
as_op mkdir -p /home/op/co/tofu/bootstrap
rm -f /tmp/tofu.args
out="$(op_sudo platform-tofu list-outputs tofu/bootstrap 2>/dev/null)"
[ "$out" = $'ipv4 = "203.0.113.5"\nkey = <sensitive>' ] && pass "an operator gets the plain list" || fail "operator list-outputs: $out"
[ "$(cat /tmp/tofu.args 2>/dev/null)" = $'init -input=false -lockfile=readonly -no-color key=plan-id\noutput -no-color key=plan-id' ] &&
  pass "list-outputs runs only init and plain output, with the plan key" || fail "list-outputs ran: $(cat /tmp/tofu.args 2>/dev/null)"
[ -z "$(find /home/op/co -user 0 -print -quit)" ] && pass "list-outputs leaves nothing root-owned in the operator's checkout" || fail "root-owned files left: $(find /home/op/co -user 0)"
rm -f /tmp/tofu.args
for extra in key -json -raw "-json key"; do
  # Word splitting is the point: "-json key" is two arguments.
  # shellcheck disable=SC2086
  op_sudo platform-tofu list-outputs tofu/bootstrap $extra >/dev/null 2>&1 && fail "list-outputs ran with '$extra'" || pass "list-outputs refuses '$extra'"
done
[ ! -e /tmp/tofu.args ] && pass "tofu never ran for an extra argument" || fail "tofu ran: $(cat /tmp/tofu.args)"
op_sudo platform-tofu output tofu/bootstrap >/dev/null 2>&1 && fail "sudo allowed output (-json) to an operator" || pass "sudo refuses output to an operator"
op_sudo platform-tofu tofu tofu/bootstrap output key >/dev/null 2>&1 && fail "sudo allowed tofu to an operator" || pass "sudo refuses tofu to an operator"
op_sudo platform-tofu list-outputs /etc >/dev/null 2>&1 && fail "sudo allowed list-outputs outside tofu/" || pass "sudo refuses list-outputs outside tofu/"
rm -f /usr/local/bin/tofu /tmp/tofu.args

echo "== 8. new-state-key: any placeholder refuses; there is no paper key or flag"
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

echo "== destroy-target address check (#996)"
addr() { (cd /tmp && platform-tofu destroy-target tofu/customers "$1" </dev/null 2>&1); }
for a in 'linode_instance.monitoring' 'module.gateway["c0test"].module.host.linode_instance.gateway' 'module.edge.cloudflare_dns_record.gateway["x.arcforge.space"]'; do
  out="$(addr "$a")"
  grep -q 'the address must look like' <<<"$out" && fail "valid address refused: $a" || pass "address accepted: $a"
done
for a in 'module.gateway[*].linode_instance.gateway' 'module..x.y' 'linode_instance.gateway; id' 'module.gateway["c0test"]' '-target=x.y'; do
  out="$(addr "$a")"
  grep -q 'the address must look like' <<<"$out" && pass "address refused: $a" || fail "bad address passed the check: $a ($out)"
done

echo
[ "$fails" = 0 ] && echo "ALL PASS" || { echo "$fails FAILED"; exit 1; }