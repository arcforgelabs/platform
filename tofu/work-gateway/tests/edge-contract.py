#!/usr/bin/env python3
"""Inspect the actual synthetic team plan at the shared-module boundary."""
import json
from pathlib import Path
import sys

events = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
assert any(e.get('test_summary', {}).get('status') == 'pass' for e in events)
plan = next(e['test_plan'] for e in events if e.get('type') == 'test_plan' and e.get('@testrun') == 'work_host_plan')

def resources(module):
    yield from module.get('resources', [])
    for child in module.get('child_modules', []):
        yield from resources(child)

rows = {r['address']: r['values'] for r in resources(plan['planned_values']['root_module'])}
app = rows['module.edge.cloudflare_zero_trust_access_application.gateway']
assert app['domain'] == 'synthetic-team.arcforge.au'
assert app['allowed_idps'] == ['idp-arcforge']
assert app['auto_redirect_to_identity']
for kind, address, emails in [
    ('staff', 'module.edge.cloudflare_zero_trust_access_group.staff', ['operator@arcforge.au', 'member@arcforge.au']),
    ('support', 'cloudflare_zero_trust_access_group.support', ['operator@arcforge.au']),
]:
    group = rows[address]
    assert [rule['email']['email'] for rule in group['include']] == emails
    assert all(rule.get('email_domain') is None for rule in group['include'])
    policy = rows['module.edge.cloudflare_zero_trust_access_policy.' + kind]
    assert policy['decision'] == 'allow' and len(policy['include']) == 1
    assert policy['include'][0]['group']['id'] == group['id']
    assert all(value is None for key, value in policy['include'][0].items() if key != 'group')
ingress = rows['module.edge.cloudflare_zero_trust_tunnel_cloudflared_config.gateway']['config']['ingress']
assert [item['hostname'] for item in ingress[:2]] == ['synthetic-team.arcforge.au', 'synthetic-team-widgets.arcforge.au']
assert ingress[0]['origin_request']['access']['required']
assert ingress[0]['origin_request']['access']['aud_tag'] == [app['aud']]
assert ingress[1]['origin_request'] is None or ingress[1]['origin_request'].get('access') is None
assert ingress[2]['service'] == 'http_status:404'
assert rows['module.edge.cloudflare_r2_bucket.backups']['name'] == 'arcforge-team-backups'
assert rows['module.edge.cloudflare_zero_trust_tunnel_cloudflared.gateway']['name'] == 'roboforge-gw'
assert set(plan['configuration']['root_module']['outputs']) == {'server_id', 'main_ip', 'fqdn', 'tailnet_key_id', 'gateway_config', 'host_secrets'}
outputs = plan['planned_values']['outputs']
assert outputs['gateway_config']['value'] == {
    'hostname': 'synthetic-team.arcforge.au', 'widget_hostname': 'synthetic-team-widgets.arcforge.au',
    'staff': {'emails': ['operator@arcforge.au', 'member@arcforge.au']}, 'support_email': 'operator@arcforge.au',
}
assert outputs['host_secrets']['sensitive']
# The real token read is apply-time because the tunnel is new. Prove the
# narrow/sensitive passthrough without pretending a plan has fetched a token.
assert plan['configuration']['root_module']['outputs']['host_secrets']['expression']['references'] == ['module.edge.host_secrets', 'module.edge']
module_outputs = plan['configuration']['root_module']['module_calls']['edge']['module']['outputs']
assert module_outputs['host_secrets']['sensitive']
assert module_outputs['host_secrets']['expression']['references'] == [
    'data.cloudflare_zero_trust_tunnel_cloudflared_token.gateway.token',
    'data.cloudflare_zero_trust_tunnel_cloudflared_token.gateway',
]
assert plan['output_changes']['host_secrets']['after_unknown'] == {'tunnel_token': True}
print('PASS: team shared edge, exact staff admission and narrow private controller handoff')
