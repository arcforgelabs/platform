#!/usr/bin/env python3
"""Validate rendered internal configs with an existing, exact stock beta package.

Usage: python3 test-internal-role-schema.py /path/to/node_modules/openclaw
No install, Gateway start, credentials, or live state. This checks the published
core schema, not plugin loading or HTTP/WS admission. Email scopes are NOT roles:
stock supports durable users.setRole(profileId, role), not by-email config.
"""
import json
from pathlib import Path
import re
import subprocess
import sys

import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROLE = Path(__file__).resolve().parents[1]
package = Path(sys.argv[1]).resolve()
assert json.loads((package / 'package.json').read_text())['version'] == '2026.11.5-beta.1'
# The npm bundle hashes file/export names; find the actual public schema export.
for module in (package / 'dist').glob('zod-schema-*.mjs'):
    export = re.search(r'OpenClawSchema as ([A-Za-z0-9_$]+)', module.read_text())
    if export:
        schema_url, schema_export = module.as_uri(), export.group(1)
        break
else:
    raise AssertionError('Pinned package does not expose its core schema')
values = yaml.safe_load((ROLE / 'defaults/main.yml').read_text()) | yaml.safe_load((ROLE / 'tests/recommended-setup-vars.yml').read_text()) | {
    'openclaw_gateway_profile': 'maintenance', 'openclaw_gateway_update_channel': 'beta',
    'openclaw_gateway_agent_id': 'aegis',
    'openclaw_gateway_identity': {'agent_name': 'Aegis', 'support_email': 'admin@arcforge.au',
                                'staff': {'emails': ['staff@arcforge.au', 'admin@arcforge.au']}},
}
configs = []
for key in [False, True]:
    values['openclaw_gateway_has_openai_key'] = key
    config = json.loads(Templar(loader=DataLoader(), variables=values).template(
        trust_as_template((ROLE / 'templates/recommended-setup.json.j2').read_text())))
    # recommended-setup.json is a patch: onboarding supplies the agent roster in production.
    config['agents']['entries'] = {'aegis': {'name': 'Aegis'}}
    configs.append(config)
program = """
const { [process.argv[2]]: schema } = await import(process.argv[1]);
let input = '';
for await (const chunk of process.stdin) input += chunk;
for (const config of JSON.parse(input)) {
  const parsed = schema.safeParse(config);
  if (!parsed.success) throw new Error(JSON.stringify(parsed.error.issues));
  const invented = structuredClone(config);
  invented.gateway.roles.assignments = {byEmail: {'staff@arcforge.au': 'member'}};
  if (schema.safeParse(invented).success) throw new Error('Expected unsupported email assignment to fail');
}
console.log('PASS: two rendered configs pass stock 2026.11.5-beta.1 core schema; byEmail is rejected');
"""
subprocess.run(['node', '--input-type=module', '-e', program, schema_url, schema_export],
               input=json.dumps(configs), text=True, check=True, timeout=30)
