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
# Knowledge is bundled. Install Lossless and the stock search provider.
plugin_home="$work/plugin-home"
mkdir -p "$plugin_home/.openclaw"
printf '{}\n' > "$plugin_home/.openclaw/openclaw.json"
read -r lossless_version < <(python3 - "$role" "$version" <<'PYTHON'
import json, sys
from pathlib import Path
role = Path(sys.argv[1])
sys.path.insert(0, str(role / 'filter_plugins'))
from managed_plugins import targets
selected = targets(json.loads((role / 'files/managed-plugins.json').read_text()), sys.argv[2])
print(selected['lossless-claw'])
PYTHON
)
HOME="$plugin_home" OPENCLAW_STATE_DIR="$plugin_home/.openclaw" OPENCLAW_CONFIG_PATH="$plugin_home/.openclaw/openclaw.json" \
  node "$work/oc/node_modules/openclaw/openclaw.mjs" plugins install \
  "clawhub:@martian-engineering/lossless-claw@$lossless_version" --no-enable --accept-capabilities
HOME="$plugin_home" OPENCLAW_STATE_DIR="$plugin_home/.openclaw" OPENCLAW_CONFIG_PATH="$plugin_home/.openclaw/openclaw.json" \
  node "$work/oc/node_modules/openclaw/openclaw.mjs" plugins install \
  "npm:@openclaw/parallel-plugin@$version" --force --pin --no-enable --accept-capabilities
for key in false true; do
  home="$plugin_home"
  ANSIBLE_LOCALHOST_WARNING=false ansible localhost -c local -i localhost, \
    -m ansible.builtin.copy \
    -a "dest=$home/.openclaw/recommended-setup.json mode=0600 content={{ lookup('ansible.builtin.template', '$role/templates/recommended-setup.json.j2') }}" \
    -e "@$role/tests/recommended-setup-vars.yml" -e "@$root/hosts/prod-arc-maint-01/gateway.yml" \
    -e "openclaw_gateway_has_openai_key=$key" -e openclaw_gateway_agent_id=aegis -e ansible_python_interpreter=auto_silent >/dev/null
  # Retain the installer's source records, as the real setup merge does.
  python3 - "$home/.openclaw" <<'PYTHON'
import json,sys
from pathlib import Path
root=Path(sys.argv[1]);config=root/'openclaw.json'
installed=json.loads(config.read_text());setup=json.loads((root/'recommended-setup.json').read_text())
plugins=installed.get('plugins', {})
plugins['entries']=dict(plugins.get('entries', {}), **setup['plugins']['entries'])
plugins['slots']=setup['plugins']['slots']
installed.update(setup);installed['plugins']=plugins
config.write_text(json.dumps(installed))
PYTHON
  HOME="$home" OPENCLAW_STATE_DIR="$home/.openclaw" OPENCLAW_CONFIG_PATH="$home/.openclaw/openclaw.json" \
    node "$work/oc/node_modules/openclaw/openclaw.mjs" config validate --json > "$work/validate-$key.json"
  # A release with no skill-workshop plugin warns and ignores its key; the
  # role (tasks/recommended-setup.yml) then moves the policy to
  # skills.workshop. Do the same here, then validate again.
  if python3 - "$work/validate-$key.json" "$home/.openclaw/openclaw.json" <<'PYTHON'
import json,sys
result=json.load(open(sys.argv[1]))
warnings=result.get('warnings') or []
if not (warnings and all(w.get('path')=='plugins.entries.skill-workshop' and 'plugin removed: skill-workshop' in w.get('message','') for w in warnings)):
    sys.exit(1)
config=json.load(open(sys.argv[2]))
entry=config['plugins']['entries'].pop('skill-workshop')
config.setdefault('skills',{})['workshop']={'autonomous':entry['config']['autonomous']}
open(sys.argv[2],'w').write(json.dumps(config))
PYTHON
  then
    HOME="$home" OPENCLAW_STATE_DIR="$home/.openclaw" OPENCLAW_CONFIG_PATH="$home/.openclaw/openclaw.json" \
      node "$work/oc/node_modules/openclaw/openclaw.mjs" config validate --json > "$work/validate-$key.json"
  fi
  python3 - "$work/validate-$key.json" <<'PYTHON'
import json,sys
result=json.load(open(sys.argv[1]))
assert result['valid'], result
assert not result.get('warnings'), result
print('PASS: complete plugin config validates without warnings')
PYTHON
  HOME="$home" OPENCLAW_STATE_DIR="$home/.openclaw" OPENCLAW_CONFIG_PATH="$home/.openclaw/openclaw.json" \
    node "$work/oc/node_modules/openclaw/openclaw.mjs" plugins list --json > "$work/plugins-$key.json"
  python3 - "$work/plugins-$key.json" "$lossless_version" <<'PYTHON'
import json,sys
plugins={p['id']:p for p in json.load(open(sys.argv[1]))['plugins']}
assert plugins['lossless-claw']['version']==sys.argv[2], plugins.get('lossless-claw')
for name in ['lossless-claw','knowledge']:
    assert plugins[name]['enabled'], plugins[name]
print('PASS: Lossless package and bundled Knowledge are enabled in inventory')
PYTHON
 done
