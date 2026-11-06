#!/usr/bin/env bash
# Verify only the new internal profile against its recorded beta release.
# No Gateway start, sign-in, provider call or real secret is used.
set -euo pipefail
role="$(cd "$(dirname "$0")/.." && pwd)"
root="$(cd "$role/../../.." && pwd)"
version="$(awk '$1 == "openclaw_gateway_version:" {print $2}' "$root/hosts/prod-arc-maint-01/gateway.yml")"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
npm install --prefix "$work/oc" --no-audit --no-fund --ignore-scripts --silent "openclaw@$version"
# Install through the pinned runtime in a synthetic HOME, not the active Gateway.
# Knowledge is bundled. Only Lossless needs a package install.
plugin_home="$work/plugin-home"
mkdir -p "$plugin_home/.openclaw"
printf '{}\n' > "$plugin_home/.openclaw/openclaw.json"
lossless_version="$(awk '$1 == "openclaw_gateway_lossless_version:" {gsub(/"/, "", $2); print $2}' "$role/defaults/main.yml")"
HOME="$plugin_home" OPENCLAW_STATE_DIR="$plugin_home/.openclaw" OPENCLAW_CONFIG_PATH="$plugin_home/.openclaw/openclaw.json" \
  node "$work/oc/node_modules/openclaw/openclaw.mjs" plugins install \
  "@martian-engineering/lossless-claw@$lossless_version" --pin --no-enable --accept-capabilities
for key in false true; do
  home="$work/home-$key"
  mkdir -p "$home/.openclaw"
  # Each config fixture discovers only this test's installed plugin.
  ln -s "$plugin_home/.openclaw/extensions" "$home/.openclaw/extensions"
  ANSIBLE_LOCALHOST_WARNING=false ansible localhost -c local -i localhost, \
    -m ansible.builtin.copy \
    -a "dest=$home/.openclaw/openclaw.json mode=0600 content={{ lookup('ansible.builtin.template', '$role/templates/golden.json.j2') }}" \
    -e "@$role/tests/golden-vars.yml" -e "@$root/hosts/prod-arc-maint-01/gateway.yml" \
    -e "openclaw_gateway_has_openai_key=$key" -e openclaw_gateway_agent_id=aegis -e ansible_python_interpreter=auto_silent >/dev/null
  HOME="$home" OPENCLAW_STATE_DIR="$home/.openclaw" OPENCLAW_CONFIG_PATH="$home/.openclaw/openclaw.json" \
    node "$work/oc/node_modules/openclaw/openclaw.mjs" config validate --json
 done
