#!/usr/bin/env python3
"""Read a PRIVATE plan JSON. Print no plan values or credentials."""
import json
import sys


def check(plan):
    # OpenTofu 1.13.1 show/test JSON has no applyable or complete fields.
    # Require its real format and successful checks, not invented flags.
    if (plan.get('format_version') != '1.2' or plan.get('terraform_version') != '1.13.1'
            or plan.get('errored') is not False
            or any(row.get('status') != 'pass' for row in plan.get('checks', []))):
        raise ValueError('unsupported or failed plan')
    if plan.get('resource_drift') or plan.get('deferred_changes'):
        raise ValueError('drift or deferred effects')
    if plan.get('prior_state', {}).get('values', {}).get('root_module', {}):
        raise ValueError('initial build requires empty prior state')
    rows = plan.get('resource_changes', [])
    if {r['address'] for r in rows} != {'linode_instance.replacement', 'linode_firewall.replacement'} or len(rows) != 2:
        raise ValueError('unexpected resources')
    for row in rows:
        if (row.get('mode') != 'managed' or row.get('previous_address') or
                row['change'].get('importing') or row['change']['actions'] != ['create']):
            raise ValueError('not two fresh creates')
    host = next(r['change']['after'] for r in rows if r['address'] == 'linode_instance.replacement')
    wanted = dict(label='prod-forge-gateway-next', region='ap-southeast',
                  type='g6-standard-2', image='linode/ubuntu26.04', backups_enabled=False)
    if any(host.get(k) != v for k, v in wanted.items()):
        raise ValueError('wrong host')
    wall = next(r['change']['after'] for r in rows if r['address'] == 'linode_firewall.replacement')
    wall_row = next(r for r in rows if r['address'] == 'linode_firewall.replacement')
    if (wall.get('inbound_policy') != 'DROP' or wall.get('outbound_policy') != 'ACCEPT'
            or wall.get('inbound') != []
            or wall_row['change'].get('after_unknown', {}).get('inbound')):
        raise ValueError('wrong firewall')
    resources = plan.get('configuration', {}).get('root_module', {}).get('resources', [])
    config = next((r for r in resources if r.get('address') == 'linode_instance.replacement'), {})
    references = config.get('expressions', {}).get('firewall_id', {}).get('references', [])
    if set(references) != {'linode_firewall.replacement.id', 'linode_firewall.replacement'}:
        raise ValueError('host is not bound to the replacement firewall')


if __name__ == '__main__':
    try:
        with open(sys.argv[1]) as stream:
            check(json.load(stream))
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        sys.exit('Refused: not the empty-state, two-create replacement plan.')
    print('Verified: two replacement creates; no existing resource action.')
