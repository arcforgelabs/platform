"""Recompute policy selection; a lock offering arbitrary extra local debs is not a minimal delta."""
from pathlib import Path
import re
import subprocess

import apt_pkg
from signed import BASE, ENV, HEX, M, need

PKG = r'[a-z0-9][a-z0-9+.\-]*'
VER = r'[0-9][A-Za-z0-9.+:~\-]*'
DEB = r'[a-z0-9][a-zA-Z0-9.+~_:\-]*\.deb'


def match_rows(plain, origin, wanted, locks, origins):
    with plain.open('rb') as stream:
        for row in apt_pkg.TagFile(stream):
            name = row['Package']
            if name not in wanted or (row['Version'], row['Architecture']) != wanted[name]:
                continue
            rel = row['Filename']
            pattern = rf"pool/{origin['component']}/[a-z0-9+.\-]+/[a-z0-9+.\-]+/{DEB}"
            need(re.fullmatch(pattern, rel) and not {'.', '..'}.intersection(rel.split('/')), 'invalid signed pool path')
            filename = Path(rel).name
            pin = dict(name=name, version=row['Version'], architecture=row['Architecture'], sha256=row['SHA256'])
            size = int(row['Size'])
            need(re.fullmatch(HEX, pin['sha256']) and 0 < size <= 512*M, 'bad signed deb hash/size')
            evidence = dict(origin, url=BASE+rel, size=size)
            if filename in locks:
                prior = origins[filename]
                need(pin == locks[filename] and (prior['url'], prior['size']) == (evidence['url'], size),
                     'conflicting signed rows')
            else:
                need(name not in {v['name'] for v in locks.values()}, 'ambiguous signed basename')
                locks[filename], origins[filename] = pin, evidence


def solve(work, status, indexes, requirements, local):
    for name in ('etc/apt/apt.conf.d', 'etc/apt/sources.list.d', 'etc/apt/preferences.d',
                 'var/lib/apt/lists/partial', 'var/cache/apt/archives/partial', 'var/log/apt'):
        (work/name).mkdir(parents=True, exist_ok=True)
    cfg = work/'audit.conf'
    cfg.write_text(f'Dir "{work}"; Dir::State::status "{status}";\n'
                   'Dir::Cache::pkgcache ""; Dir::Cache::srcpkgcache "";\n'
                   'APT::Architecture "amd64"; APT::Architectures { "amd64"; };\n'
                   'APT::Get::Always-Include-Phased-Updates "true";\n')
    cmd = ['apt-get', '--simulate', '--no-download', '--no-remove', '--no-upgrade', '--no-install-recommends']
    for idx in indexes:
        cmd += ['--with-source', str(idx)]
    out = subprocess.run(cmd + ['install', *requirements, *local], env=dict(ENV, APT_CONFIG=str(cfg)), cwd=work,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=120).stdout.decode()
    selected = {}
    upgrades = 0
    for line in out.splitlines():
        need(not line.startswith(('Remv ', 'Purg ', 'The following held packages will be changed',
                                  'The following packages will be DOWNGRADED')), 'forbidden APT change')
        if line.startswith('Inst '):
            m = re.fullmatch(rf'Inst ({PKG})(?::amd64)?(?: \[({VER})\])? \(({VER}) [^()]* \[(amd64|all)\]\)(?: \[[^\]]*\])*', line)
            need(m, 'unknown APT install operation')
            name, old, ver, arch = m.groups()
            need(name not in selected and (not old or apt_pkg.version_compare(ver, old) > 0), 'duplicate or non-upgrade')
            upgrades += bool(old)
            selected[name] = (ver, arch)
    with status.open('rb') as stream:
        for row in apt_pkg.TagFile(stream):
            need(not (row['Status'].startswith('hold ') and row['Package'] in selected), 'held package would change')
    summary = re.findall(r'^(\d+) upgraded, (\d+) newly installed, (\d+) to remove and \d+ not upgraded\.$', out, re.M)
    need(summary == [(str(upgrades), str(len(selected)-upgrades), '0')], 'unaccounted APT change')
    return selected
