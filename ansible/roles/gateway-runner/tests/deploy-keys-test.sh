#!/usr/bin/env bash
# Runs tasks/deploy-keys.yml against this machine, in a throwaway folder:
#   bash ansible/roles/gateway-runner/tests/deploy-keys-test.sh
# Needs ansible-playbook and ssh-keygen. Never touches /root or the gateway.
set -euo pipefail
ROLE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }

mkdir -p "$work/secrets/plan" "$work/secrets/apply"
chmod 700 "$work/secrets" "$work/secrets/plan" "$work/secrets/apply"
for mode in plan apply; do
  printf 'AWS_ACCESS_KEY_ID=a\nAWS_SECRET_ACCESS_KEY=b\n' >"$work/secrets/$mode/wazuh-host.env"
  chmod 600 "$work/secrets/$mode/wazuh-host.env"
done
# A stale line from an older key is replaced, not doubled.
echo 'TF_VAR_gateway_ssh_public_key=ssh-ed25519 OLD old' >>"$work/secrets/apply/wazuh-host.env"

cat >"$work/play.yml" <<PLAY
- hosts: localhost
  connection: local
  gather_facts: false
  vars_files: [$ROLE/defaults/main.yml]
  tasks:
    - ansible.builtin.include_tasks: $ROLE/tasks/deploy-keys.yml
PLAY
run() {
  ANSIBLE_LOCALHOST_WARNING=false ANSIBLE_INVENTORY_UNPARSED_WARNING=false \
    ansible-playbook "$work/play.yml" \
    -e "platform_deploy_key_dir=$work/ssh" -e "platform_secrets_dir=$work/secrets" \
    -e "platform_deploy_key_owner=$(id -un)" -e "platform_deploy_key_group=$(id -gn)" \
    -e "platform_repo_root=$ROLE/../../.." -e "playbook_dir=$ROLE/../../playbooks" "$@"
}

mkdir -m 0700 "$work/ssh"
run --check >"$work/check.log" || { cat "$work/check.log"; fail "check with new keys"; }
grep -Eq 'changed=[1-9][0-9]* ' "$work/check.log" || fail "check did not predict key creation"
[ -z "$(ls -A "$work/ssh")" ] || fail "check wrote key material or SSH config"
! grep -q '^TF_VAR_gateway_ssh_public_key=' "$work/secrets/plan/wazuh-host.env" || fail "check wrote a public key"

run >"$work/first.log" || { cat "$work/first.log"; fail "first run"; }
key="$work/ssh/wazuh-deploy"
[ "$(stat -c %a "$key")" = 600 ] || fail "private key is not 0600"
[ "$(stat -c %a "$work/ssh")" = 700 ] || fail "ssh dir is not 0700"
pub="$(cut -d' ' -f1,2 "$key.pub")"
for mode in plan apply; do
  f="$work/secrets/$mode/wazuh-host.env"
  [ "$(grep -c '^TF_VAR_gateway_ssh_public_key=' "$f")" = 1 ] || fail "$mode: not one key line"
  grep -q "^TF_VAR_gateway_ssh_public_key=$pub " "$f" || fail "$mode: wrong key line"
  grep -q '^AWS_SECRET_ACCESS_KEY=b$' "$f" || fail "$mode: other lines lost"
  [ "$(stat -c %a "$f")" = 600 ] || fail "$mode: file is not 0600"
done
! grep -q PRIVATE "$work/secrets/plan/wazuh-host.env" "$work/secrets/apply/wazuh-host.env" || fail "private key in an env file"
grep -q "^Host wazuh-1$" "$work/ssh/config" || fail "no Host block"
grep -q "IdentityFile $key$" "$work/ssh/config" || fail "no IdentityFile"
# Each OpenBao voter gets its own block with the one OpenBao key (#1206 check 4).
for h in prod-forge-openbao prod-forge-openbao-2 prod-forge-openbao-3 prod-forge-openbao-4 prod-forge-openbao-5; do
  awk -v h="$h" '$1=="Host"{on=($2==h)} on' "$work/ssh/config" >"$work/block"
  grep -q "HostName $h.tail652898.ts.net$" "$work/block" || fail "$h: wrong or no HostName"
  grep -q "IdentityFile $work/ssh/openbao-deploy$" "$work/block" || fail "$h: not the OpenBao key"
  grep -q "IdentitiesOnly yes" "$work/block" || fail "$h: other keys allowed"
done
# The voters keep their known_hosts pin under the short name Ansible used.
for h in prod-forge-openbao-2 prod-forge-openbao-3 prod-forge-openbao-4 prod-forge-openbao-5; do
  awk -v h="$h" '$1=="Host"{on=($2==h)} on' "$work/ssh/config" | grep -q "HostKeyAlias $h$" || fail "$h: no HostKeyAlias"
done
[ ! -e "$work/secrets/plan/grafana.env" ] || fail "an env file was made"
# A key with no host and no stack (workstation-deploy): made
# once and root-only, with no Host block and no env file.
ws="$work/ssh/workstation-deploy"
[ "$(stat -c %a "$ws")" = 600 ] || fail "workstation key is not 0600"
! grep -q "workstation-deploy" "$work/ssh/config" || fail "Host block for a key with no host"
ls "$work/secrets/plan" "$work/secrets/apply" | grep -q workstation && fail "env file for a key with no stack"
grep -q "$(cut -d' ' -f2 "$ws.pub")" "$work/first.log" || fail "public half not printed"
! grep -q PRIVATE "$work/first.log" || fail "private key printed"

# A second run keeps the same key and changes nothing.
before="$(ssh-keygen -lf "$key.pub")"
run >"$work/second.log" || { cat "$work/second.log"; fail "second run"; }
[ "$(ssh-keygen -lf "$key.pub")" = "$before" ] || fail "the key changed on a second run"
grep -Eq 'changed=0 ' "$work/second.log" || { cat "$work/second.log"; fail "the second run changed something"; }
[ "$(grep -c '^Host wazuh-1$' "$work/ssh/config")" = 1 ] || fail "Host block doubled"
[ "$(grep -c '^Host prod-forge-openbao-2$' "$work/ssh/config")" = 1 ] || fail "extra Host block doubled"

# No env file: the key and the SSH block are still made, and no file appears.
rm -rf "$work/secrets/plan/wazuh-host.env" "$work/secrets/apply/wazuh-host.env" "$work/ssh"
run >"$work/third.log" || { cat "$work/third.log"; fail "run with no env files"; }
[ -f "$key" ] && [ ! -e "$work/secrets/plan/wazuh-host.env" ] || fail "no-env-file run"

echo "deploy-keys: all tests passed"
