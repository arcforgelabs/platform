#!/usr/bin/env bash
# pass and fail always succeed, so A && pass || fail is safe here.
# shellcheck disable=SC2015
# Attack tests for platform-tofu and the operator sudo rule (from its
# security reviews). Run it as root in a throwaway container, never on a real
# host:
#
#   docker run --rm --tmpfs /run:rw,noexec,nosuid,nodev \
#     -v "$PWD/ansible/roles/gateway-runner:/role:ro" \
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
t = jinja2.Environment(loader=jinja2.FileSystemLoader("/role/templates")).get_template("sudoers-operators.j2")
# The YubiKey gate is in the rule: only an account whose every key is a
# verify-required security key may write; any other plans and reads outputs.
yubikey = "verify-required sk-ssh-ed25519@openssh.com AAAA op-yk"
plain = t.render(ansible_managed="test", platform_operators=[
    {"name": "nokey", "ssh_public_key": "ssh-ed25519 AAAA nokey"},
    {"name": "mixed", "ssh_public_key": yubikey, "ssh_backup_keys": ["ssh-ed25519 AAAA plain"]}],
    platform_mint_scripts=[{"dest": "mint-token"}])
for name in ("nokey", "mixed"):
    rule = [line for line in plain.splitlines() if line.startswith(name + " ALL=")]
    assert rule == [name + " ALL=(root) NOPASSWD: /usr/local/sbin/platform-tofu plan tofu/*, "
                    "/usr/local/sbin/platform-tofu list-outputs tofu/*"], rule
print(t.render(ansible_managed="test", platform_operators=[{"name": "op", "ssh_public_key": yubikey}],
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

in_tty() { script -qec "$*" /dev/null; }

echo "== 4-6. Registered provider children retain real lock/source/state/plan boundaries"
as_op touch /run/platform-tofu/unowned.lock 2>/dev/null && fail "an operator can create a lock" || pass "an operator cannot create files in /run/platform-tofu"
# Ambient root/TTY is no longer a provider owner. Exercise the same real Bash
# engine/source verifier through the bounded process fixture. ordinary_pipeline
# retains main_source/load_env with synthetic credentials and a real private
# executable; native authentication/root installation remain fixture boundaries.
# Do not bless a generic root checkout or retired older-commit environment.
python3 -I /workspace/ansible/roles/gateway-runner/tests/test-platform-job-context.py \
  -k box_workspace_and_parent_state_lock_fd \
  -k real_shell_source_verifier_link \
  -k ordinary_owner \
  -k ordinary_pipeline \
  -k lock_directory_custody \
  -k running_unit_state \
  -k candidate_authority_and_snapshot_copy_drift \
  -k missing_activation_never_falls_back_to_attended_source &&
  pass "real root process/source/lock/state controls" || fail "registered root process controls"

echo "== 7. list-outputs: an operator reads outputs with each sensitive one hidden, and nothing more (#634)"
# The fake prints what plain `tofu output` prints, and records its arguments
# and which key it got.
# shellcheck disable=SC2016 # the fake script's own variables
printf '#!/bin/sh\nmkdir -p "${TF_DATA_DIR:-.terraform}"\necho "$* key=$AWS_ACCESS_KEY_ID" >>/tmp/tofu.args\n[ "$1" = output ] && printf "ipv4 = \\"203.0.113.5\\"\\nkey = <sensitive>\\n"\nexit 0\n' >/tmp/fake-tofu
install -o root -g root -m 0755 /tmp/fake-tofu /usr/local/bin/tofu
as_op mkdir -p /home/op/co/tofu/bootstrap
rm -f /tmp/tofu.args /tmp/sdrun.args /tmp/sdrun.tar
op_sudo platform-tofu list-outputs tofu/bootstrap >/dev/null 2>&1 || fail "operator list-outputs did not start"
# The checkout is untrusted, as for plan: OpenTofu never runs as root in it (#1312).
[ ! -e /tmp/tofu.args ] && pass "list-outputs runs no OpenTofu as root in the checkout" || fail "list-outputs ran tofu as root: $(cat /tmp/tofu.args)"
grep -qx 'DynamicUser=yes' /tmp/sdrun.args && grep -qx '/usr/local/libexec/platform-runner/platform-tofu-sandbox' /tmp/sdrun.args &&
  grep -qx 'outputs' /tmp/sdrun.args && pass "list-outputs runs in the plan's throwaway unit" || fail "list-outputs unit: $(tr '\n' ' ' </tmp/sdrun.args)"
listing="$(tar -tf /tmp/sdrun.tar 2>&1 || true)"
grep -q 'tofu/bootstrap/main.tf' <<<"$listing" && ! grep -aq 'plan-id' /tmp/sdrun.tar &&
  pass "list-outputs sends the checkout as a stream, with no root-only content" || fail "list-outputs stream: ${listing//$'\n'/;}"
# The unit side: platform-tofu-sandbox outputs, as an unprivileged user, gets
# only init and plain output, the plan key, and puts only the outputs on stdout.
install -o root -g root -m 0755 /tmp/fake-tofu /opt/platform-tools/bin/tofu
install -d -o op -m 0700 /tmp/sandbox-creds
printf 'AWS_ACCESS_KEY_ID=plan-id\n' >/tmp/sandbox-creds/provider && echo synthetic >/tmp/sandbox-creds/state-passphrase
chown op /tmp/sandbox-creds/*
rm -f /tmp/tofu.args
# A clean stream: the unit's own tar filter refuses the planted links above.
mkdir -p /tmp/sandbox-src/tofu/bootstrap && echo 'terraform {}' >/tmp/sandbox-src/tofu/bootstrap/main.tf
tar -C /tmp/sandbox-src -cf /tmp/sandbox.tar .
out="$(as_op env CREDENTIALS_DIRECTORY=/tmp/sandbox-creds /role/files/platform-tofu-sandbox outputs tofu/bootstrap </tmp/sandbox.tar 2>/dev/null)"
[ "$out" = $'ipv4 = "203.0.113.5"\nkey = <sensitive>' ] && pass "an operator gets the plain list" || fail "sandbox outputs: $out"
[ "$(cat /tmp/tofu.args 2>/dev/null)" = $'init -input=false -lockfile=readonly -no-color key=plan-id\noutput -no-color key=plan-id' ] &&
  pass "list-outputs runs only init and plain output, with the plan key" || fail "list-outputs ran: $(cat /tmp/tofu.args 2>/dev/null)"
rm -rf /opt/platform-tools/bin/tofu /tmp/sandbox-creds /tmp/sandbox-src /tmp/sandbox.tar /tmp/sdrun.args /tmp/sdrun.tar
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

echo "== 9. Real direct/root-sudo/nested-root cannot bootstrap native effects"
install -o root -g root -m 0755 /role/files/platform-ordinary-provider /usr/local/sbin/platform-ordinary-provider
install -o root -g root -m 0755 /role/files/platform-job-context /usr/local/libexec/platform-runner/platform-job-context
# No provider/state credentials or selected-source receipt is needed. Each
# real root invocation must refuse before effects. A kernel without audit
# metadata proves only that absence fails closed, not the root-identity guard.
audit_unavailable=false
if [ ! -r /proc/self/loginuid ] || [ ! -r /proc/self/sessionid ]; then
  audit_unavailable=true
fi
for shape in direct root-sudo nested-root; do
  rm -f /tmp/fake-sops-ran-as-root
  case "$shape" in
    direct) out="$(env -u PLATFORM_JOB_CONTEXT /usr/local/sbin/platform-tofu apply tofu/bootstrap aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa 2>&1)"; code=$? ;;
    root-sudo) out="$(env -u PLATFORM_JOB_CONTEXT SUDO_USER=op SUDO_UID=1991 SSH_CONNECTION=forged sudo -n /usr/local/sbin/platform-tofu apply tofu/bootstrap aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa 2>&1)"; code=$? ;;
    nested-root) out="$(env -u PLATFORM_JOB_CONTEXT python3 -I -c 'import subprocess,sys;sys.exit(subprocess.run(["sudo","-n","/usr/local/sbin/platform-tofu","apply","tofu/bootstrap","a"*40]).returncode)' 2>&1)"; code=$? ;;
  esac
  if [ "$code" -eq 0 ] || [ -e /tmp/fake-sops-ran-as-root ]; then
    fail "$shape allowed native effects ($code): $out"
  elif [ "$out" = 'ordinary provider refused: ordinary owner requires its native sudo admission' ] ||
       [ "$out" = 'ordinary provider refused: native invoker is root or crossed a privilege transition' ]; then
    pass "$shape: real kernel native refusal before provider/credentials"
  elif [ "$audit_unavailable" = true ] &&
       [ "$out" = 'ordinary provider refused: native process observation unavailable or changed' ]; then
    pass "$shape: missing kernel audit metadata refused before effects; root-identity guard not qualified"
  else
    fail "$shape did not reach a supported native refusal ($code): $out"
  fi
done
# The selected ordinary_pipeline tests exercise real state-floor decisions,
# source/mount checks and credential/environment ordering through registered
# children. ordinary_owner covers exact-one-delete/saved-plan dispatch. Neither
# is native SSH/sudo acceptance. The root calls above use real processes;
# audit-unavailable results do not qualify the root-identity guard. Do not
# restore root-flag/TTY bypasses to turn this green.

echo
[ "$fails" = 0 ] && echo "ALL PASS" || { echo "$fails FAILED"; exit 1; }