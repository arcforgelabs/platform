#!/usr/bin/env python3
"""Build or check #1634 input bytes. Never install, fetch, boot or run them."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from zipfile import ZipFile

import yaml

ROOT = Path(__file__).resolve().parents[5]
PRE = 'aba85749b4943efe44e22c89d4331be5f578fefd'
TARGET = 'd7a53f63c0195b6c3664eefe75a95d10f0317705'
CANDIDATE = '8eb82f0fc924db040ef45c303c9ad2c05cb044ca'
IMAGE = '7b90593f5532b49b7e3fe3d2743f0d1f0d822e5b07cebcd8e00c0df8069ecab9'
ROLE = 'ansible/roles/gateway-runner/tasks/'
ENV = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'HOME': '/nonexistent',
       'GIT_ALLOW_PROTOCOL': '', 'GIT_NO_REPLACE_OBJECTS': '1', 'GIT_NO_LAZY_FETCH': '1'}
LOCK = 'ubuntu.lock.json'
STATUS = 'image-dpkg-status'
RECEIPT = 'release-inputs.json'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def blob(ref, name):
    return subprocess.check_output(['git', 'cat-file', 'blob', ref + ':' + name], cwd=ROOT, env=ENV)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(stream):
    return hashlib.file_digest(stream, 'sha256').hexdigest()


def regular(path):
    require(stat.S_ISREG(path.lstat().st_mode), f'not a regular input: {path.name}')
    return path


def check_file(path, expected):
    with regular(path).open('rb') as f:
        require(digest(f) == expected, f'wrong SHA-256: {path.name}')


def plan():
    versions = blob(PRE, 'versions.yaml')
    installer = blob(PRE, 'scripts/install-ansible')
    for name, data in [('versions.yaml', versions), ('scripts/install-ansible', installer)]:
        for ref in (TARGET, CANDIDATE):
            require(data == blob(ref, name), ref + ' changes ' + name)
    v = yaml.safe_load(versions)
    assets = {}
    for group in ('tools', 'packages'):
        for name, pin in v[group].items():
            filename = pin['url'].split('/')[-1]
            require(filename not in assets, 'duplicate release asset')
            assets[filename] = dict(pin, kind=group, name=name)
    core = v['python']['ansible-core']
    assets[f"ansible_core-{core['version']}-py3-none-any.whl"] = dict(core, name='ansible-core', kind='wheel',
        url=f"https://pypi.org/project/ansible-core/{core['version']}/#files")
    direct = set()
    for ref in (PRE, CANDIDATE):
        names = set()
        for taskfile in ('main.yml', 'operators.yml'):
            for task in yaml.safe_load(blob(ref, ROLE + taskfile)):
                if 'ansible.builtin.apt' in task:
                    names.update(task['ansible.builtin.apt']['name'])
        if ref == PRE:
            direct = names
        require(names == direct, 'candidate changes apt requirements')
    return {'pre': PRE, 'target': TARGET, 'candidate': CANDIDATE, 'image_sha256': IMAGE, 'collections': ['ansible.builtin'],
            'versions_sha256': sha(versions), 'installer_sha256': sha(installer), 'assets': assets,
            'role_apt_names': sorted(direct),
            'base_requirements': ['apt', 'dpkg', 'systemd', 'openssh-server', 'python3-apt', 'tar', 'gzip', 'sudo']}


def members(path, wanted):
    """Read only the named regular members of an already hash-verified archive."""
    found = {}
    if path.suffix == '.zip':
        with ZipFile(path) as z:
            for i in z.infolist():
                if i.filename not in wanted:
                    continue
                require(i.filename not in found and not i.is_dir() and
                        stat.S_IFMT(i.external_attr >> 16) in (0, stat.S_IFREG), 'ambiguous/non-file zip member')
                with z.open(i) as f:
                    found[i.filename] = digest(f)
    else:
        with tarfile.open(path, 'r|gz') as t:
            for i in t:
                name = i.name.removeprefix('./')
                if name not in wanted:
                    continue
                require(name not in found and i.isfile(), 'ambiguous/non-file tar member')
                with t.extractfile(i) as f:
                    found[name] = digest(f)
    require(set(found) == set(wanted), f'missing release member: {path.name}')
    return found


def exact(directory, files):
    require(directory.is_dir() and not directory.is_symlink(), 'need a real input directory')
    actual = {p.name for p in directory.iterdir()}
    require(actual == set(files), 'missing: ' + ', '.join(sorted(set(files) - actual)) +
            '; unexpected: ' + ', '.join(sorted(actual - set(files))))


def runtime(directory, build):
    # Copy the actual installer; the pip site config is scoped to its guest venv.
    if build:
        directory.mkdir()
        (directory / 'scripts').mkdir()
    else:
        exact(directory, {'versions.yaml', 'scripts', 'pip.conf'})
        exact(directory / 'scripts', {'install-ansible'})
    source = {'versions.yaml': blob(PRE, 'versions.yaml'),
              'scripts/install-ansible': blob(PRE, 'scripts/install-ansible'),
              'pip.conf': b'[global]\nno-index = true\nfind-links = file:///run/gateway-1634/release\nno-cache-dir = true\n'}
    for name, data in source.items():
        path = directory / name
        if build:
            path.write_bytes(data)
        else:
            require(regular(path).read_bytes() == data, 'wrong runtime input: ' + name)


def release(directory, p, build):
    assets = p['assets']
    # The output receipt is derived anew, not an authority for input pins.
    exact(directory, set(assets) if build else set(assets) | {RECEIPT, 'runtime'})
    installed = {}
    for filename, pin in assets.items():
        path = directory / filename
        check_file(path, pin['sha256'])
        if pin['kind'] == 'tools':
            files = members(path, pin['files']) if 'files' in pin else {pin['name']: pin['sha256']}
            installed[f"{pin['name']}-{pin['version']}"] = files
    runtime(directory / 'runtime', build)
    receipt = json.dumps(dict(p, installed_tool_sha256=installed), indent=2, sort_keys=True).encode() + b'\n'
    if build:
        (directory / RECEIPT).write_bytes(receipt)
    else:
        require(regular(directory / RECEIPT).read_bytes() == receipt, 'release receipt mismatch')


def ubuntu_inputs(cache, pin, p):
    require(bool(re.fullmatch('[0-9a-f]{64}', pin or '')), 'need independently reviewed Ubuntu lock SHA-256')
    raw = regular(cache / LOCK).read_bytes()
    require(sha(raw) == pin, 'wrong Ubuntu lock SHA-256')
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), 'duplicate key in Ubuntu lock')
        return obj
    lock = json.loads(raw, object_pairs_hook=unique)
    require(lock['image_sha256'] == IMAGE and lock['suite'] == 'resolute' and lock['architecture'] == 'amd64',
            'wrong Ubuntu image, suite or architecture')
    require(re.fullmatch('[0-9a-f]{64}', lock['status_sha256']), 'invalid dpkg status digest')
    packages = lock['debs']
    require(isinstance(packages, dict), 'need locked debs by release basename')
    cf, = [(k, v) for k, v in p['assets'].items() if v['kind'] == 'packages' and v['name'] == 'cloudflared']
    packages = dict(packages)
    require(cf[0] not in packages, 'cloudflared already pinned by the role')
    packages[cf[0]] = dict(cf[1], architecture='amd64')
    names = set()
    for filename, row in packages.items():
        require(re.fullmatch(r'[a-z0-9][a-zA-Z0-9.+~_%:-]*\.deb', filename), 'unsafe .deb filename')
        require(re.fullmatch(r'[a-z0-9][a-z0-9+.\-]*', row['name']) and row['architecture'] in ('all', 'amd64')
                and re.fullmatch(r'[0-9][A-Za-z0-9.+:~\-]*', row['version']) and
                re.fullmatch('[0-9a-f]{64}', row['sha256']), 'invalid .deb pin')
        require(row['name'] not in names, 'conflicting .deb versions')
        names.add(row['name'])
    return packages, lock['status_sha256']


def simulate(directory, debs, requirements):
    # Isolate apt from host lists, package status, auto state, configuration and hooks.
    with tempfile.TemporaryDirectory(prefix='deps-apt-') as tmp:
        work = Path(tmp)
        for name in ('etc/apt/apt.conf.d', 'etc/apt/sources.list.d', 'var/lib/apt/lists/partial',
                     'var/cache/apt/archives/partial', 'var/lib/dpkg', 'var/log/apt'):
            (work / name).mkdir(parents=True)
        shutil.copyfile(directory / STATUS, work / 'var/lib/dpkg/status')
        cfg = work / 'apt.conf'
        cfg.write_text(f'Dir "{work}";\nDir::State::status "{work}/var/lib/dpkg/status";\n'
                       'APT::Architecture "amd64"; APT::Architectures { "amd64"; };\n')
        cmd = ['apt-get', '--simulate', '--no-download', '--no-remove', '--no-install-recommends', 'install',
               *requirements, *(str((directory / f).resolve()) for f in sorted(debs))]
        r = subprocess.run(cmd, cwd=work, env=dict(ENV, APT_CONFIG=str(cfg)), capture_output=True, timeout=120)
        require(r.returncode == 0, 'no offline apt solution for this image/status, package set and requirements')


def ubuntu(directory, p, pin):
    debs, status = ubuntu_inputs(directory, pin, p)
    exact(directory, {LOCK, STATUS, *debs})
    check_file(directory / STATUS, status)
    for filename, row in debs.items():
        path = directory / filename
        check_file(path, row['sha256'])
        identity = subprocess.check_output(['dpkg-deb', '--show', '--showformat=${Package}\t${Version}\t${Architecture}',
                                            str(path.absolute())], env=ENV).decode()
        require(identity.split('\t') == [row['name'], row['version'], row['architecture']],
                'wrong package identity: ' + filename)
    simulate(directory, debs, p['role_apt_names'] + p['base_requirements'])


def run(action, group, cache, output, pin):
    p = plan()
    if action == 'plan':
        print(json.dumps(p, indent=2, sort_keys=True))
        return
    def check(directory, build):
        if group == 'release':
            release(directory, p, build)
        else:
            ubuntu(directory, p, pin)
    if action == 'verify':
        check(cache, False)
    else:
        require(not os.path.lexists(output), 'output must not exist')
        expected = set(p['assets']) if group == 'release' else {LOCK, STATUS, *ubuntu_inputs(cache, pin, p)[0]}
        exact(cache, expected)
        with tempfile.TemporaryDirectory(dir=output.parent, prefix='.deps-') as tmp:
            staged = Path(tmp) / 'inputs'
            staged.mkdir(mode=0o700)
            for name in sorted(expected):
                shutil.copyfile(regular(cache / name), staged / name)
            check(staged, True)
            staged.rename(output)
    print(f'{group} input bytes verified; not an installation or full-role result')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    actions.add_parser('plan')
    for cmd in ('build', 'verify'):
        sub = actions.add_parser(cmd)
        sub.add_argument('group', choices=('release', 'ubuntu'))
        sub.add_argument('directory', type=Path)
        if cmd == 'build':
            sub.add_argument('output', type=Path)
        sub.add_argument('--ubuntu-lock-sha256')
    args = parser.parse_args()
    require(os.geteuid() != 0, 'run unprivileged')
    run(args.action, getattr(args, 'group', None), getattr(args, 'directory', None),
        getattr(args, 'output', None), getattr(args, 'ubuntu_lock_sha256', None))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
        sys.exit(str(e))
