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
for key in false true; do
  home="$work/home-$key"
  mkdir -p "$home/.openclaw"
  ANSIBLE_LOCALHOST_WARNING=false ansible localhost -c local -i localhost, \
    -m ansible.builtin.copy \
    -a "dest=$home/.openclaw/openclaw.json mode=0600 content={{ lookup('ansible.builtin.template', '$role/templates/golden.json.j2') }}" \
    -e "@$role/tests/golden-vars.yml" -e "@$root/hosts/prod-arc-maint-01/gateway.yml" \
    -e "openclaw_gateway_has_openai_key=$key" -e openclaw_gateway_agent_id=aegis -e ansible_python_interpreter=auto_silent >/dev/null
  HOME="$home" OPENCLAW_STATE_DIR="$home/.openclaw" OPENCLAW_CONFIG_PATH="$home/.openclaw/openclaw.json" \
    node "$work/oc/node_modules/openclaw/openclaw.mjs" config validate --json
 done
