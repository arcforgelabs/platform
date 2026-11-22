"""Resolve against exact signed historical lists; never update, install or fetch via APT."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
import re

import apt_pkg

from safeio import G, M, digest, fetch, need
from image import ARCHIVE, run, signed

STAMP = '20261109T000000Z'
AT = datetime.strptime(STAMP, '%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc)
BASE = f'https://snapshot.ubuntu.com/ubuntu/{STAMP}/'
HOSTS = {'snapshot.ubuntu.com'}
# No Valid-Until in these three signed releases. Date <= AT alone would
# accept a replay of any older signed publication from the same pocket.
# Bind the complete InRelease bytes served for STAMP; still require gpgv.
INRELEASE = {
    'resolute': ('45f95ce276cdba3e41870516a130e03c58b8b7a79e9546b0efe9e526d255740c', 135549),
    'resolute-updates': ('f100a1a2f57a39b2f67a7f34219a462c474d4c275b456a94c2d5f1bccf077f25', 137401),
    'resolute-security': ('7f66b756f1b4eb0dee5076fe9cd08c7502510da510a86fa25f888449a131f7fe', 137403),
}
POCKETS = tuple(INRELEASE)
COMPONENTS = ('main','universe')
PKG = r'[a-z0-9][a-z0-9+.\-]*'
VER = r'[0-9][A-Za-z0-9.+:~\-]*'
HEX = r'[0-9a-f]{64}'


def index_pin(release, pocket, name):
    s = apt_pkg.TagSection(release)
    need(s['Origin']=='Ubuntu' and s['Suite']==pocket and s['Codename']=='resolute' and
         'amd64' in s['Architectures'].split() and name.split('/')[0] in s['Components'].split(), 'wrong signed release')
    need(parsedate_to_datetime(s['Date']) <= AT and ('Valid-Until' not in s or AT <= parsedate_to_datetime(s['Valid-Until'])),
         'release not valid at chosen snapshot')
    rows = [r.split() for r in s['SHA256'].splitlines() if r.split() and r.split()[-1]==name]
    need(len(rows)==1 and len(rows[0])==3 and re.fullmatch(HEX,rows[0][0]) and rows[0][1].isdigit(), f'{pocket}: unsigned/ambiguous {name}')
    return rows[0][0], int(rows[0][1])


def indices(work, evidence):
    origins = {}
    for pocket in POCKETS:
        url = BASE+'dists/'+pocket+'/'
        sig = evidence/(pocket+'_InRelease')
        try:
            fetch(url+'InRelease', sig, 4*M, HOSTS, *INRELEASE[pocket])
            release = signed(work, ARCHIVE, sig)
        except (ValueError, OSError) as error:
            raise ValueError(f'{STAMP} {pocket}: pinned InRelease fetch/verification failed') from error
        for component in COMPONENTS:
            rel = component+'/binary-amd64/Packages'
            csum,csize = index_pin(release,pocket,rel+'.xz')
            usum,usize = index_pin(release,pocket,rel)
            need(0 < csize <= 64*M and 0 < usize <= 384*M, f'{pocket}/{rel}: signed index sizes outside bounds')
            plain = work/(pocket+'_'+component+'_Packages')
            packed = evidence/(plain.name+'.xz')
            fetch(url+rel+'.xz', packed, 64*M, HOSTS, csum, csize)
            # Do not hand an unbounded compressed stream to libapt.
            run(['xz','-dc','--memlimit-decompress=256MiB',str(packed)], work, usize, plain, 120)
            need(plain.stat().st_size == usize and digest(plain)==usum,f'{pocket}/{rel}: signed expanded index mismatch')
            origins[plain] = dict(pocket=pocket,component=component,index=url+rel+'.xz',index_sha256=csum,
                                  index_size=csize, expanded_sha256=usum, expanded_size=usize,
                                  inrelease_sha256=INRELEASE[pocket][0])
    return origins


def plan_ops(text):
    result = {}
    upgrades = 0
    for line in text.splitlines():
        need(not line.startswith(('Remv ', 'Purg ', 'The following packages will be DOWNGRADED',
                                  'The following held packages will be changed')), 'unsupported APT operation')
        if not line.startswith('Inst '):
            continue
        m = re.fullmatch(rf'Inst ({PKG})(?::amd64)?(?: \[({VER})\])? \(({VER}) [^()]* \[(amd64|all)\]\)(?: \[[^\]]*\])*',line)
        need(m is not None, 'unrecognized APT selection')
        name,old,ver,arch = m.groups()
        need(name not in result and len(result)<512 and (old is None or apt_pkg.version_compare(old,ver)<0), 'reinstall, downgrade or duplicate')
        result[name] = (ver,arch)
        upgrades += old is not None
    # Account for every installation/upgrade; don't quietly accept a new output format.
    summary = re.findall(r'^(\d+) upgraded, (\d+) newly installed, (\d+) to remove and \d+ not upgraded\.$',text,re.M)
    need(len(summary)==1 and tuple(map(int,summary[0]))==(upgrades, len(result)-upgrades, 0),
         'APT summary disagreement')
    return result


def resolve(work, status, sources, requirements, local_debs):
    for d in ('etc/apt/apt.conf.d', 'etc/apt/sources.list.d','etc/apt/preferences.d',
              'var/lib/apt/lists/partial','var/cache/apt/archives/partial','var/log/apt'):
        (work/d).mkdir(parents=True,exist_ok=True)
    cfg = work/'apt.conf'
    cfg.write_text(f'Dir "{work}"; Dir::State::status "{status}";\n'
                   'Dir::Cache::pkgcache ""; Dir::Cache::srcpkgcache "";\n'
                   'APT::Architecture "amd64"; APT::Architectures { "amd64"; };\n'
                   'APT::Get::Always-Include-Phased-Updates "true";\n')
    cmd = ['apt-get','--simulate','--no-download','--no-remove','--no-upgrade','--no-install-recommends']
    for p in sources:
        cmd.extend(['--with-source',str(p)])
    out = run(cmd+['install',*requirements,*map(str,local_debs)],work,4*M,seconds=120,env={'APT_CONFIG':str(cfg)})
    selected = plan_ops(out.decode())
    with status.open('rb') as f:
        for row in apt_pkg.TagFile(f):
            if row['Status'].startswith('hold '):
                need(row['Package'] not in selected, 'would change held package')
    return selected


def selection(sources, wanted):
    files, origins, found = {}, {}, set()
    total = 0
    for path, origin in sources.items():
        with path.open('rb') as f:
            for row in apt_pkg.TagFile(f):
                name, ver, arch = row['Package'], row['Version'], row['Architecture']
                if wanted.get(name) != (ver,arch):
                    continue
                rel = row['Filename']
                need(re.fullmatch(r'pool/'+origin['component']+r'/[a-z0-9+.-]+/[a-z0-9+.-]+/[a-z0-9][a-zA-Z0-9.+~_%:-]*\.deb',rel)
                     and not set(rel.split('/')) & {'.','..'} and '%' not in rel and re.fullmatch(HEX,row['SHA256']), 'unsafe deb origin')
                base = Path(rel).name
                lock = dict(name=name, version=ver, architecture=arch, sha256=row['SHA256'])
                n = int(row['Size'])
                need(0<n<=512*M, 'deb size bound')
                if name in found:
                    need(files.get(base)==lock and origins[base]['url']==BASE+rel and origins[base]['size']==n,'conflicting signed selection')
                    continue
                need(base not in files, 'duplicate package filename')
                files[base] = lock
                origins[base] = dict(origin,url=BASE+rel,size=n)
                found.add(name)
                total += n
                need(total < 2*G, 'Ubuntu delta too large')
    need(found==wanted.keys(), 'selected package missing from signed indices')
    return files, origins
