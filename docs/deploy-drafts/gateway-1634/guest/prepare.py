#!/usr/bin/env python3
"""Prepare a private NoCloud seed directory; no network, Ansible or host installs."""
import argparse
import base64
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import verify as candidate

MANIFEST_SHA = 'f2bf97db903cb0c89a4a0869d8ae602d55b5fabb548597bdb2016ebaf2550e2b'


def baseline():
    raw = (HERE.parent / 'manifest.json').read_bytes()
    if candidate.sha(raw) != MANIFEST_SHA:
        raise ValueError('unreviewed manifest')
    m = json.loads(raw)
    current, = m['current']
    shelf = m['current'][current]['pre']
    files, data, links = {}, {}, {current: shelf}
    absent = m['required_absent'] + [m['current'][current]['target']]

    def regular(path, entry):
        digest = entry['sha256']
        if digest not in data:
            if 'content' in entry:
                content = entry['content'].encode()
            elif entry.get('source') == candidate.POLICY:
                content = candidate.sudo_bytes(candidate.BASE)
            else:
                content = candidate.blob(candidate.BASE, entry['source'])
            if candidate.sha(content) != digest:
                raise ValueError(f'wrong #1607 bytes: {path}')
            data[digest] = base64.b64encode(content).decode()
        files[path] = [int(entry['mode'], 8), digest]

    for path, transition in m['tools'].items():
        entry = transition.get('both', transition.get('pre'))
        if entry is None:
            absent.append(path)
            continue
        regular(f"{shelf}/{entry['shelf_path']}", entry)
        if entry['fixed'] == 'regular':
            regular(path, entry)
        else:
            links[path] = entry['fixed']
    for path, transition in m['fixed_regular'].items():
        regular(path, transition.get('both', transition.get('pre')))
    dirs = ['/opt/platform-tools', '/opt/platform-tools/releases', shelf, shelf + '/sbin',
            shelf + '/libexec', shelf + '/libexec/platform-runner', '/usr/local/sbin',
            candidate.LIB, candidate.CONFIG]
    return dict(shelf=shelf, files=files, links=links, dirs=dirs, absent=absent, data=data)


def seed(output):
    # Create-only. Nothing is ever extracted or installed on the runner.
    output.mkdir(mode=0o700)
    blobs = {'baseline.json': json.dumps(baseline(), sort_keys=True).encode(),
             'guest.py': (HERE / 'guest.py').read_bytes()}
    config = dict(users=[], disable_root=True, ssh_pwauth=False, allow_public_ssh_keys=False,
                  cloud_init_modules=['set_hostname', 'write_files'], cloud_config_modules=['runcmd'],
                  cloud_final_modules=['scripts_user', 'power_state_change'],
                  write_files=[dict(path='/run/rehearsal/' + name, permissions='0600', encoding='gz+b64',
                                    content=base64.b64encode(gzip.compress(raw, mtime=0)).decode())
                               for name, raw in blobs.items()],
                  runcmd=[['/usr/bin/python3', '-I', '/run/rehearsal/guest.py']],
                  power_state=dict(mode='poweroff', delay='now', timeout=30))
    (output / 'user-data').write_text('#cloud-config\n' + json.dumps(config) + '\n')
    (output / 'meta-data').write_text('instance-id: iid-fixture-1634\nlocal-hostname: rehearsal-1634\n')
    (output / 'network-config').write_text('version: 2\nethernets: {}\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('new_seed_dir', type=Path)
    seed(p.parse_args().new_seed_dir)
