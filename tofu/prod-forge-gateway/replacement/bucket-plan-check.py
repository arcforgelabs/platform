"""Source-only contract for a future admitted bootstrap owner. No apply."""
ADDRESS = 'cloudflare_r2_bucket.state["prod-forge-gateway-next"]'
EXPECTED = dict(account_id='fdc03af65091401927c0557d895df743',
                name='arcforge-platform-tfstate-prod-forge-gateway-next',
                location='oc', storage_class='Standard')


def check(plan):
    """Check effects only. The future owner must generate and bind the saved plan.

    Pinned OpenTofu show -json does not attest generation flags or custody.
    Require a successful full refresh and project the exact saved bytes there.
    """
    def need(ok):
        if not ok:
            raise ValueError('replacement bucket plan refused')

    need(plan.get('format_version') == '1.2' and plan.get('terraform_version') == '1.13.1'
         and plan.get('errored') is False
         and not plan.get('deferred_changes') and not plan.get('resource_drift'))
    need(all(c['status'] == 'pass' and all(i['status'] == 'pass' for i in c.get('instances', []))
             for c in plan.get('checks', [])))
    rows = plan['resource_changes']
    addresses = [r['address'] for r in rows]
    need(len(addresses) == len(set(addresses)))
    changes = []
    for row in rows:
        body = row['change']
        need('previous_address' not in row and not body.get('importing') and not body.get('generated_config'))
        if body['actions'] == ['no-op']:
            continue
        changes.append(row)
    need(len(changes) == 1)
    row = changes[0]
    body = row['change']
    need(row['address'] == ADDRESS and row['mode'] == 'managed'
         and row['type'] == 'cloudflare_r2_bucket' and body['actions'] == ['create']
         and body['before'] is None)
    need(all(body['after'].get(k) == v and not body['after_unknown'].get(k) for k, v in EXPECTED.items()))
