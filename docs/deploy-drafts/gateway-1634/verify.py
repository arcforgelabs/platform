#!/usr/bin/env python3
"""Reconstruct #1634 from local Git objects. Never run a tool or a playbook."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from jinja2 import Environment, StrictUndefined
import yaml

HERE = Path(__file__).resolve().parent
BASE = 'aba85749b4943efe44e22c89d4331be5f578fefd'
TARGET = 'd7a53f63c0195b6c3664eefe75a95d10f0317705'
ROLE = 'ansible/roles/gateway-runner'
CONFIG = '/etc/arcforge/platform'
LIB = '/usr/local/libexec/platform-runner'
CURRENT = '/opt/platform-tools/current'
POLICY = f'{ROLE}/templates/openclaw-operator-sudoers.j2'


def blob(commit, path):
    # An incomplete partial clone must fail, not fetch the missing object.
    return subprocess.check_output(['git', '--no-replace-objects', 'cat-file', 'blob', f'{commit}:{path}'],
                                   cwd=HERE, env={**os.environ, 'GIT_ALLOW_PROTOCOL': '', 'GIT_NO_LAZY_FETCH': '1'})


def sha(data):
    return hashlib.sha256(data).hexdigest()


def shelf(commit):
    raw = blob(commit, f'{ROLE}/defaults/main.yml')
    defaults = yaml.safe_load(raw)
    tools = defaults['platform_shelf_tools'] + [dict(s, dir='sbin', mode='0755') for s in defaults['platform_mint_scripts']]
    entries = {}
    identity = ''
    for t in tools:
        dest, directory, mode = t['dest'], t['dir'], t['mode']
        subpath = {'sbin': 'sbin', 'libexec': 'libexec/platform-runner'}[directory] + '/' + dest
        path = defaults[f'platform_{directory}_dir'] + '/' + dest
        digest = sha(blob(commit, t['src']))
        if path in entries:
            raise ValueError(f'duplicate fixed path: {path}')
        entries[path] = dict(source=t['src'], shelf_path=subpath, mode=mode, sha256=digest,
                             fixed='regular' if dest in defaults['platform_shelf_plain'] else f'{CURRENT}/{subpath}')
        # The name-shelf task hashes the short dir token, not the on-disk subpath.
        identity += f'{directory}/{dest} {mode} {digest};'
    return entries, sha(identity.encode())[:40], sha(raw)


def sudo_bytes(commit):
    # Rehearsal render for the enabled Arc identity, not a digest read from a host.
    template = Environment(trim_blocks=True, keep_trailing_newline=True, undefined=StrictUndefined)
    return template.from_string(blob(commit, POLICY).decode()).render(
        ansible_managed='Ansible managed', platform_cert_operator={'account': 'arc-operator'}).encode()


def fixed_inputs(commit):
    files = [(f'{ROLE}/files/platform-operator-command', f'{LIB}/platform-operator-command', '0755'),
             (f'{ROLE}/files/platform-device-pickup', '/usr/local/sbin/platform-device-pickup', '0755'),
             ('docs/secrets/register.toml', f'{CONFIG}/secret-register.toml', '0644'),
             ('scripts/secrets/expiry-watch', f'{LIB}/platform-secret-register', '0755')]
    for name in ('platform-secret-register', 'platform-box-users-sync'):
        for suffix in ('service', 'timer'):
            unit = f'{name}.{suffix}'
            files.append((f'{ROLE}/files/{unit}', f'/etc/systemd/system/{unit}', '0644'))
    rows = {path: dict(source=src, mode=mode, sha256=sha(blob(commit, src))) for src, path, mode in files}
    rows['/etc/sudoers.d/platform-openclaw-operator'] = dict(source=POLICY, mode='0440',
        template_sha256=sha(blob(commit, POLICY)), sha256=sha(sudo_bytes(commit)))
    rows[f'{CONFIG}/box-users-sync.ref'] = dict(content=BASE + '\n', mode='0644', sha256=sha((BASE + '\n').encode()))
    return rows


def transitions(pre, target):
    # Stable paths are listed once; "both" represents identical complete records.
    # null means absent, not an unknown digest or a don't-care.
    rows = {}
    for path in sorted(pre.keys() | target.keys()):
        a, b = pre.get(path), target.get(path)
        rows[path] = {'both': a} if a == b else {'pre': a, 'target': b}
    return rows


def manifest():
    pre, previous, d1 = shelf(BASE)
    target, candidate, d2 = shelf(TARGET)
    return dict(schema=1, purpose='offline candidate only', host='prod-forge-gateway',
        commits=dict(pre=BASE, target=TARGET), defaults_sha256=dict(pre=d1, target=d2),
        ownership='root:root (all modeled objects, including symlinks)',
        current={CURRENT: dict(pre=f'/opt/platform-tools/releases/{previous}', target=f'/opt/platform-tools/releases/{candidate}')},
        shelf_directory_mode='0755', tools=transitions(pre, target),
        fixed_regular=transitions(fixed_inputs(BASE), fixed_inputs(TARGET)),
        required_absent=[f'{CONFIG}/stack-key-sources.json'])


def encoded():
    return (json.dumps(manifest(), indent=2) + '\n').encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--emit', action='store_true', help='write the canonical manifest to stdout instead of comparing')
    parser.add_argument('--manifest', type=Path, default=HERE / 'manifest.json', help='manifest to check')
    args = parser.parse_args()
    actual = encoded()
    if args.emit:
        sys.stdout.buffer.write(actual)
    elif actual != args.manifest.read_bytes():
        sys.exit('Mismatch: manifest.json differs from the two pinned Git trees; compare --emit output.')
    else:
        print(f'OK: offline candidate manifest SHA-256 {sha(actual)}')


if __name__ == '__main__':
    main()
