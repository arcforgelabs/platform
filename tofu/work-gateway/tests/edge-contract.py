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
assert app['domain'] == 'team.arcforge.space'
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
assert [item['hostname'] for item in ingress[:2]] == ['team.arcforge.space', 'synthetic-team-widgets.arcforge.space']
assert ingress[0]['origin_request']['access']['required']
assert ingress[0]['origin_request']['access']['aud_tag'] == [app['aud']]
assert ingress[1]['origin_request'] is None or ingress[1]['origin_request'].get('access') is None
assert ingress[2]['service'] == 'http_status:404'
assert rows['module.edge.cloudflare_r2_bucket.backups']['name'] == 'arcforge-team-backups'
assert rows['module.edge.cloudflare_zero_trust_tunnel_cloudflared.gateway']['name'] == 'roboforge-gw'
assert set(plan['configuration']['root_module']['outputs']) == {'server_id', 'main_ip', 'fqdn', 'tailnet_key_id', 'gateway_config', 'host_secrets'}
outputs = plan['planned_values']['outputs']
assert outputs['gateway_config']['value'] == {
    'hostname': 'team.arcforge.space', 'widget_hostname': 'synthetic-team-widgets.arcforge.space',
    'staff': {'emails': ['operator@arcforge.au', 'member@arcforge.au']}, 'support_email': 'operator@arcforge.au',
}
assert outputs['host_secrets']['sensitive']
# The real token read is apply-time because the tunnel is new. Prove the
# narrow/sensitive passthrough without pretending a plan has fetched a token.
assert plan['configuration']['root_module']['outputs']['host_secrets']['expression']['references'] == ['module.edge.host_secrets', 'module.edge']
module_outputs = plan['configuration']['root_module']['module_calls']['edge']['module']['outputs']
assert module_outputs['host_secrets']['sensitive']
assert module_outputs['host_secrets']['expression']['references'] == ['local.tunnel_token']
# The work Gateway leaves token_from_secret at its default (false), so the
# module reads the token from Cloudflare's API (#998 added the secret route).
edge_call = plan['configuration']['root_module']['module_calls']['edge']
assert 'token_from_secret' not in edge_call.get('expressions', {})
token_reads = [r for r in edge_call['module']['resources']
               if r['address'] == 'data.cloudflare_zero_trust_tunnel_cloudflared_token.gateway']
assert len(token_reads) == 1
assert token_reads[0]['count_expression']['references'] == ['var.token_from_secret']
assert plan['output_changes']['host_secrets']['after_unknown'] == {'tunnel_token': True}
# Console-driven access: one organization claim rule for the Arc Forge
# account, and no address rule. Support keeps its own group.
account_plan = next(e['test_plan'] for e in events if e.get('type') == 'test_plan' and e.get('@testrun') == 'account_access_admits_the_arc_forge_account')
account_rows = {r['address']: r['values'] for r in resources(account_plan['planned_values']['root_module'])}
# The plan test separately pins this output to Keycloak's internal account.
account_id = account_plan['planned_values']['outputs']['gateway_config']['value']['box']['account']
account_include = account_rows['module.edge.cloudflare_zero_trust_access_group.staff']['include']
assert [(i['oidc']['claim_name'], i['oidc']['claim_value'], i['oidc']['identity_provider_id']) for i in account_include] == [('organization', account_id, 'idp-arcforge')]
assert all(i['email'] is None and i['email_domain'] is None for i in account_include)
print('PASS: team shared edge, exact staff admission and narrow private controller handoff')
