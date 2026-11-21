#!/usr/bin/env bash
# Real role, localhost only. No release download, sudo, or installation.
set -euo pipefail
roles=$(cd "$(dirname "$0")/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export ANSIBLE_NOCOLOR=1 ANSIBLE_ROLES_PATH="$roles" ANSIBLE_CONFIG="$work/ansible.cfg" ANSIBLE_HOME="$work/ansible"
export HTTPS_PROXY=http://127.0.0.1:1 https_proxy=http://127.0.0.1:1 NO_PROXY='' no_proxy=''
printf '[defaults]\nremote_tmp=%s/remote\n' "$work" > "$ANSIBLE_CONFIG"
prefix="$work/arcforge"
home="$work/home"
doc="$home/.openclaw/workspace/AGENTS.md"
mkdir -p "$(dirname "$doc")"
printf 'Keep these operator instructions.\n' > "$work/original"
cp "$work/original" "$doc"
cat > "$work/check.yml" <<'PLAY'
- hosts: localhost
  gather_facts: false
  tasks:
    - ansible.builtin.import_role:
        name: openclaw-gateway
        tasks_from: octopool
PLAY
check=(ansible-playbook -i localhost, -c local --check --diff "$work/check.yml"
       -e "octopool_prefix=$prefix" -e "openclaw_gateway_home=$home" -e "openclaw_gateway_user=$(id -un)")
"${check[@]}" | tee "$work/plan"
release="$prefix/octopool/0.9.10"
for file in octopool.tar.gz octopool; do
  grep -F "changed: [localhost] => (item=$release/$file)" "$work/plan" >/dev/null
done
grep -A1 -F "$prefix/octopool/octopool -> $release/octopool" "$work/plan" | grep -F 'changed: [localhost]' >/dev/null
grep -Fx '+<!-- BEGIN PLATFORM MANAGED OCTOPOOL ROUTING -->' "$work/plan" >/dev/null
grep -Fx '+<!-- END PLATFORM MANAGED OCTOPOOL ROUTING -->' "$work/plan" >/dev/null
grep -Fx ' Keep these operator instructions.' "$work/plan" >/dev/null
cmp "$doc" "$work/original"
test ! -e "$prefix"

# An orphaned marker is not a fresh install: stop instead of replacing text.
printf '<!-- END PLATFORM MANAGED OCTOPOOL ROUTING -->\n' >> "$doc"
cp "$doc" "$work/ambiguous"
if "${check[@]}" > "$work/refusal" 2>&1; then echo 'accepted ambiguous markers' >&2; exit 1; fi
grep -F 'Refusing ambiguous Octopool routing markers' "$work/refusal" >/dev/null || { cat "$work/refusal"; exit 1; }
cmp "$doc" "$work/ambiguous"
test ! -e "$prefix"
# A symlink in the privileged install path must not be treated as absent.
cp "$work/original" "$doc"
mkdir "$work/foreign"
ln -s "$work/foreign" "$prefix"
if "${check[@]}" > "$work/refusal" 2>&1; then echo 'accepted redirected release path' >&2; exit 1; fi
grep -F "failed: [localhost] (item=$prefix)" "$work/refusal" >/dev/null || { cat "$work/refusal"; exit 1; }
test "$(readlink "$prefix")" = "$work/foreign"
test ! -e "$work/foreign/octopool"
cmp "$doc" "$work/original"
echo 'PASS: read-only first-install plan; ambiguous block and redirected install path refused.'
