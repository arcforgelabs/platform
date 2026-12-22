#!/usr/bin/env python3
"""Propose stable ClawHub releases. Never install or execute registry content."""
import json
from pathlib import Path
import re
import urllib.parse
import urllib.request

FILE = Path('ansible/roles/openclaw-gateway/files/managed-plugins.json')


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}', value):
        raise ValueError('Expected a stable three-part version')
    return tuple(map(int, value.split('.')))


def candidate(policy, detail):
    name = policy['package']
    package = detail['package']
    if (package['name'] != name or detail['owner']['handle'] != name[1:].split('/')[0]
            or package['family'] != 'code-plugin' or package.get('isDeprecated')):
        raise ValueError('Unexpected ClawHub package, publisher or status')
    latest = package['latestVersion']
    if package['tags']['latest'] != latest or package['tags'].get('stable', latest) != latest:
        raise ValueError('Latest and stable differ. Review the release channels.')
    if version(latest) <= max(map(version, policy['releases'])):
        return None
    compat = package['compatibility']
    floor = compat['minGatewayVersion']
    version(floor)
    if compat['pluginApiRange'] != '>=' + floor:
        raise ValueError('Review the API range before adding this release')
    return latest, floor


def main():
    catalog = json.loads(FILE.read_text())
    changed = False
    for policy in catalog.values():
        name = policy['package']
        url = 'https://clawhub.ai/api/v1/packages/' + urllib.parse.quote(name, safe='')
        with urllib.request.urlopen(url, timeout=20) as response:
            if response.geturl() != url:
                raise ValueError('Unexpected package endpoint')
            selected = candidate(policy, json.loads(response.read(512 * 1024)))
        if selected:
            latest, floor = selected
            policy['releases'][latest] = floor
            print(f'Propose {name} {latest} for OpenClaw {floor} or later')
            changed = True
    if changed:
        FILE.write_text(json.dumps(catalog, indent=2) + '\n')


if __name__ == '__main__':
    main()
