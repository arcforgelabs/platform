#!/usr/bin/env python3
"""Check a redacted evidence index. Never collects or authenticates evidence."""
import json
import re
import sys

# Each case requires a confirmation from the system that owns the boundary.
CASES = {
    'own-connector': ('edge', 'allow'),
    'other-connector-control': ('edge', 'allow'),
    'other-connector': ('edge', 'deny'),
    'own-network-control': ('network', 'allow'),
    'fleet-network': ('network', 'deny'),
    'other-network-control': ('network', 'allow'),
    'other-tenant-network': ('network', 'deny'),
    'own-backup-control': ('storage', 'allow'),
    'other-backup-control': ('storage', 'allow'),
    'other-tenant-backups': ('storage', 'deny'),
    'backup-admin': ('storage', 'deny'),
    'management-control': ('management', 'allow'),
    'fleet-management': ('management', 'deny'),
    'other-tenant-management': ('management', 'deny'),
    'old-identity-after-revoke': ('edge', 'deny'),
}


def check(report):
    if not isinstance(report, dict) or set(report) != {'revision', 'run', 'cases'}:
        return ['invalid report header']
    revision, run = report['revision'], report['run']
    if not isinstance(revision, str) or not re.fullmatch(r'[0-9a-f]{40}', revision):
        return ['invalid revision']
    if not isinstance(run, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', run):
        return ['invalid run identifier']
    rows = report['cases']
    if not isinstance(rows, dict) or set(rows) - CASES.keys():
        return ['invalid case index']
    errors = []
    seen = set()
    for case, (observer, outcome) in CASES.items():
        row = rows.get(case)
        if not isinstance(row, dict) or set(row) != {'observer', 'result', 'ref'}:
            errors.append(f'{case}: missing or invalid evidence')
        elif (row['observer'], row['result']) != (observer, outcome):
            errors.append(f'{case}: expected {outcome} from {observer}')
        elif not isinstance(row['ref'], str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', row['ref']):
            errors.append(f'{case}: missing or invalid evidence reference')
        elif (observer, row['ref']) in seen:
            errors.append(f'{case}: evidence reference already used')
        else:
            seen.add((observer, row['ref']))
    return errors


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('duplicate JSON key')
    return obj


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Usage: python3 check-containment-evidence.py INDEX.json')
    try:
        with open(sys.argv[1], encoding='utf-8') as source:
            errors = check(json.load(source, object_pairs_hook=unique_object))
    except (OSError, ValueError, RecursionError):
        sys.exit('Invalid or unreadable evidence index.')
    if errors:
        sys.exit('\n'.join(errors))
    print('Index complete. Review the original off-box evidence before drawing a conclusion.')
