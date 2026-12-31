#!/usr/bin/env bash
# Real role, localhost only. No release download or installation.
set -euo pipefail
roles=$(cd "$(dirname "$0")/../.." && pwd)
work=$(mktemp -d)
# A later fixture allows traversal. Keep the captured output owner-only.
(umask 077; touch "$work/plan" "$work/refusal")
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
       -e '{"octopool_command_directories":[]}'
       -e "octopool_command_link=$work/bin/octopool"
       -e "octopool_prefix=$prefix" -e "openclaw_gateway_home=$home" -e "openclaw_gateway_user=$(id -un)")
# Ansible diffs can contain operator instructions. Keep them in the private
# scratch directory for assertions, including when a check fails.
trap 'echo "Octopool check failed at line $LINENO" >&2' ERR
"${check[@]}" > "$work/plan" 2>&1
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

grep -A1 -F 'Predict the Octopool command link or refuse an unmanaged entry' "$work/plan" | grep -F 'changed: [localhost]' >/dev/null
test ! -e "$work/bin"

# Never replace an existing command or a dangling foreign link.
mkdir "$work/bin"
printf 'Unmanaged command\n' > "$work/bin/octopool"
cp "$work/bin/octopool" "$work/unmanaged"
for kind in file link; do
  if "${check[@]}" > "$work/refusal" 2>&1; then echo "accepted unmanaged command $kind" >&2; exit 1; fi
  grep -A4 -F 'Predict the Octopool command link or refuse an unmanaged entry' "$work/refusal" |
    grep -F 'fatal: [localhost]: FAILED!' >/dev/null
  if [[ "$kind" == file ]]; then
    cmp "$work/bin/octopool" "$work/unmanaged"
    rm "$work/bin/octopool"
    ln -s "$work/foreign-client" "$work/bin/octopool"
  else
    test "$(readlink "$work/bin/octopool")" = "$work/foreign-client"
    unlink "$work/bin/octopool"
  fi
  test ! -e "$prefix"
  cmp "$doc" "$work/original"
done

# Reject a redirected destination ancestor before touching a command entry.
ln -s "$work/bin" "$work/redirect"
if "${check[@]}" -e "{\"octopool_command_directories\":[\"$work/redirect\"]}" > "$work/refusal" 2>&1; then
  echo 'accepted redirected command directory' >&2; exit 1
fi
grep -F "failed: [localhost] (item=$work/redirect)" "$work/refusal" >/dev/null
test "$(readlink "$work/redirect")" = "$work/bin"
test ! -e "$prefix"
cmp "$doc" "$work/original"

# An orphaned marker is not a fresh install: stop instead of replacing text.
printf '<!-- END PLATFORM MANAGED OCTOPOOL ROUTING -->\n' >> "$doc"
cp "$doc" "$work/ambiguous"
if "${check[@]}" > "$work/refusal" 2>&1; then echo 'accepted ambiguous markers' >&2; exit 1; fi
grep -F 'Refusing ambiguous Octopool routing markers' "$work/refusal" >/dev/null
cmp "$doc" "$work/ambiguous"
test ! -e "$prefix"
# A symlink in the privileged install path must not be treated as absent.
cp "$work/original" "$doc"
mkdir "$work/foreign"
ln -s "$work/foreign" "$prefix"
if "${check[@]}" > "$work/refusal" 2>&1; then echo 'accepted redirected release path' >&2; exit 1; fi
grep -F "failed: [localhost] (item=$prefix)" "$work/refusal" >/dev/null
test "$(readlink "$prefix")" = "$work/foreign"
test ! -e "$work/foreign/octopool"
cmp "$doc" "$work/original"
# Give the unprivileged installer group search access, but not the gateway user.
# Only fixture construction needs root; never run the role as root.
unlink "$prefix"
sudo -n install -d -o root -g "$(id -gn)" -m 0710 "$prefix"
trap 'rmdir "$prefix"; rm -rf "$work"' EXIT
chmod 0711 "$work" "$home" "$home/.openclaw" "$home/.openclaw/workspace"
chmod 0644 "$doc"
test -x "$prefix"
sudo -n -u nobody test ! -x "$prefix"
# The CI controller's private Python environment is not executable by nobody.
if ANSIBLE_REMOTE_TEMP=/tmp ANSIBLE_PIPELINING=true "${check[@]}" -e ansible_python_interpreter=/usr/bin/python3 -e openclaw_gateway_user=nobody > "$work/refusal" 2>&1; then
  echo 'accepted install path inaccessible to the gateway user' >&2; exit 1
fi
grep -F "Cannot traverse Octopool directory: $prefix" "$work/refusal" >/dev/null
test "$(stat -c '%u:%a' "$prefix")" = '0:710'
test ! -e "$prefix/octopool"
cmp "$doc" "$work/original"
echo 'PASS: read-only first-install plan; ambiguous block, redirected and inaccessible install paths refused.'
