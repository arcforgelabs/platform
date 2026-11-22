#!/usr/bin/python3
"""Audit an already-held #1634 staging ZIP offline. No extraction to user paths or input execution."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
from zipfile import BadZipFile, ZipFile, ZIP_STORED

import apt_pkg
import signed
from closure import DEB, match_rows, solve
from signed import digest, HEX, M, need

sys.path.insert(0, str(Path(__file__).resolve().parent.parent/'deps'))
import inputs  # shared original release pins, archive-member checks, deb identity & local APT verification


PLAN_SHA256 = 'aa0b40f2cafa8edcc13344f22a472bb1bed0053a7b8f67d6ce56dbc878893798'


def plan_digest(plan):
    return hashlib.sha256((json.dumps(plan, sort_keys=True, indent=2)+'\n').encode()).hexdigest()


def unique(pairs):
    obj = dict(pairs)
    need(len(obj) == len(pairs), 'duplicate JSON key')
    return obj


def load_json(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def unpack(path, work, plan, expected):
    st = path.lstat()
    need(stat.S_ISREG(st.st_mode) and 22 < st.st_size <= 2047*M and digest(path) == expected, 'wrong candidate ZIP')
    with path.open('rb') as raw:
        raw.seek(-22, 2)
        magic, d1, d2, n1, n2, size, start, comment = struct.unpack('<4s4H2IH', raw.read(22))
        need(magic == b'PK\x05\x06' and d1 == d2 == comment == 0 and 0 < n1 == n2 <= 1024 and
             0 < size < M and start+size+22 == st.st_size, 'not a bounded single-disk staging ZIP')
    names = {'provenance/'+f: M for f in ('SHA256SUMS', 'SHA256SUMS.gpg')}
    names.update({'release/'+f: 768*M for f in plan['assets']})
    names.update({'provenance/candidate.json': 4*M, 'ubuntu/image-dpkg-status': 32*M, 'ubuntu/ubuntu.lock.json': 4*M})
    for pocket in signed.POCKETS:
        names['provenance/'+pocket+'_InRelease'] = 4*M
        for c in signed.COMPONENTS:
            names[f'provenance/{pocket}_{c}_Packages.xz'] = 64*M
    for group in ('ubuntu', 'provenance', 'release'):
        (work/group).mkdir()
    with ZipFile(path) as z, path.open('rb') as raw:
        infos = z.infolist()
        actual = {i.filename for i in infos}
        need(len(actual) == len(infos) == n1 and names.keys() <= actual, 'missing/duplicate ZIP members')
        end = total = 0
        for i in sorted(infos, key=lambda item: item.header_offset):
            key = i.filename
            limit = names.get(key) or (512*M if re.fullmatch('ubuntu/'+DEB, key) else 0)
            need(i.orig_filename == key and not i.extra and not i.comment and i.flag_bits == 0 and
                 stat.S_ISREG(i.external_attr >> 16) and i.compress_type == ZIP_STORED and
                 0 < i.file_size == i.compress_size <= limit and i.header_offset == end, 'unexpected ZIP member')
            raw.seek(end)
            hdr = struct.unpack('<4s5H3I2H', raw.read(30))
            need(hdr[0] == b'PK\x03\x04' and hdr[2:4] == (0, 0) and hdr[6:9] == (i.CRC, i.file_size, i.file_size)
                 and hdr[9:] == (len(key), 0) and raw.read(len(key)) == key.encode('ascii'), 'unexpected ZIP framing')
            end = raw.tell() + i.file_size
            total += i.file_size
        need(end == start and total <= 2044*M, 'unexpected ZIP payload size')
        need(shutil.disk_usage(work).free >= total + 640*M, 'insufficient private scratch headroom')
        for i in infos:
            with z.open(i) as src, (work/i.filename).open('xb') as dst:
                shutil.copyfileobj(src, dst, M)
            need((work/i.filename).stat().st_size == i.file_size, 'short ZIP member')


def origin_matches(key, pin, receipt):
    if receipt['sha256'] != pin['sha256']:
        return False
    url = receipt['url']
    if key == 'cloudflared_2026.8.2_amd64.deb':
        return (pin['kind'], pin['name'], pin['version'], pin['sha256'], url) == (
            'packages', 'cloudflared', '2026.8.2', 'c805c7c8102190c04dfc16e3b4cc4acc9007d5b19b3afbcd608ea6fed7645a43',
            'https://github.com/cloudflare/cloudflared/releases/download/2026.8.2/cloudflared-linux-amd64.deb')
    if pin['kind'] != 'wheel':
        return url == pin['url']
    loc = urlsplit(url)
    return (loc.scheme == 'https' and loc.netloc == 'files.pythonhosted.org' and not loc.query and
            not loc.fragment and loc.path.endswith('/'+key))


def review(work, plan, status_pin, archive_ring, cloud_ring, signer, mark=lambda _: None):
    mark('inventory')
    rel, ub, ev = (work/name for name in ('release', 'ubuntu', 'provenance'))
    status = ub/inputs.STATUS
    need(digest(status) == status_pin, 'status differs from independent image extraction')
    lock_file = ub/inputs.LOCK
    lock = load_json(lock_file)
    lock_hash = digest(lock_file)
    metadata = load_json(ev/'candidate.json')
    headers = dict(image_sha256=plan['image_sha256'], status_sha256=status_pin, architecture='amd64', suite='resolute')
    need(set(lock) == set(headers) | {'debs'} and all(lock[k] == v for k, v in headers.items()), 'wrong lock header')
    debs = lock['debs']
    need(isinstance(debs, dict) and len(debs) < 512 and {p.name for p in ub.iterdir()} ==
         {inputs.STATUS, inputs.LOCK, *debs}, 'wrong locked inventory')
    wanted = {}
    for filename, row in debs.items():
        need(re.fullmatch(DEB, filename) and set(row) == {'name', 'version', 'architecture', 'sha256'} and
             row['name'] != 'cloudflared' and row['name'] not in wanted, 'invalid or repeated locked package')
        wanted[row['name']] = (row['version'], row['architecture'])
    mark('release')
    signed.verify_image(work, ev, plan['image_sha256'], cloud_ring, signer)
    inputs.release(rel, plan, True)  # generate derived runtime and receipt in this private copy only
    cf, = [key for key, pin in plan['assets'].items() if pin['name'] == 'cloudflared']
    os.link(rel/cf, ub/cf)  # the bundle carries only one copy
    locks, origins, records, indexes = {}, {}, [], []
    mark('indexes')
    for xz, plain, evidence in signed.indices(work, ev, archive_ring):
        indexes.append(xz)
        records.append(evidence)
        match_rows(plain, evidence, wanted, locks, origins)
    need(locks == debs, 'lock does not match signed package identities and hashes')
    for f, row in origins.items():
        need((ub/f).stat().st_size == row['size'] and digest(ub/f) == locks[f]['sha256'], 'signed .deb size/digest mismatch')
    requirements = sorted(set(plan['role_apt_names'] + plan['base_requirements']))
    expected = dict(wanted, cloudflared=(plan['assets'][cf]['version'], 'amd64'))
    for lists, packages in ((indexes, [ub/cf]), ([], [ub/cf, *(ub/f for f in sorted(debs))])):
        mark('apt-index' if lists else 'apt-local')
        need(solve(work, status, lists, requirements, packages) == expected, 'lock is not exact offline APT selection')
    mark('provenance')
    plan_hash = plan_digest(plan)
    facts = dict(plan_sha256=plan_hash, lock_sha256=lock_hash, snapshot_utc=signed.STAMP,
                 indices=records, ubuntu_debs=origins, requirements=requirements)
    need(all(metadata[k] == v for k, v in facts.items()), 'candidate provenance disagrees with independent evidence')
    image = metadata['image']
    need(image['sha256'] == plan['image_sha256'] and image['url'] == signed.IMAGE_URL and image['signer'] == signer and
         image['status_sha256'] == status_pin, 'candidate image facts mismatch')
    files = metadata['release_files']
    need(set(files) == set(plan['assets']), 'release origin inventory mismatch')
    for key, pin in plan['assets'].items():
        need(origin_matches(key, pin, files[key]), 'release source disagreement')
    # The lock hash passed here is not trusted on arrival. All signed-index, selection and external status
    # checks above must have succeeded first. This last pass checks actual Debian control fields as well.
    mark('deb-check')
    inputs.ubuntu(ub, plan, lock_hash)
    return dict(lock_sha256=lock_hash, source_plan_sha256=plan_hash, image_sha256=plan['image_sha256'],
                status_sha256=status_pin, snapshot_utc=signed.STAMP, inrelease_sha256=signed.POCKETS,
                archive_keyring_sha256=digest(archive_ring), image_keyring_sha256=digest(cloud_ring),
                image_signer=signer, apt_version=apt_pkg.VERSION, locked_ubuntu_debs=len(debs), release_files=len(files))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('zip', type=Path)
    ap.add_argument('--zip-sha256', required=True, help='from the independently identified staging run')
    ap.add_argument('--image-status-sha256', required=True, help='from independent extraction, NEVER the candidate')
    ap.add_argument('--scratch', type=Path, required=True, help='existing private directory on an admitted offline host')
    args = ap.parse_args()
    need(os.geteuid() != 0, 'run unprivileged')
    st = args.scratch.lstat()
    scratch = args.scratch.resolve()
    need(stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid() and not st.st_mode & 0o077 and
         re.fullmatch(r'/[a-zA-Z0-9/_.-]+', str(scratch)), 'unsafe scratch')
    need(all(re.fullmatch(HEX, v) for v in (args.zip_sha256, args.image_status_sha256)), 'expected external SHA-256 pins')
    os.umask(0o077)
    # Keep even the existing verifier's temporary apt tree here; no ambient APT configuration.
    os.environ.pop('APT_CONFIG', None)
    apt_pkg.init_system()
    plan = inputs.plan()
    need(plan_digest(plan) == PLAN_SHA256, 'source plan disagrees with historical input pins')
    with tempfile.TemporaryDirectory(dir=scratch, prefix='audit-') as tmp:
        work = Path(tmp)
        tempfile.tempdir = tmp
        unpack(args.zip, work, plan, args.zip_sha256)
        result = review(work, plan, args.image_status_sha256, signed.trusted_ring(signed.ARCHIVE),
                        signed.trusted_ring(signed.CLOUD), signed.IMAGE_SIGNER)
    print(json.dumps(dict(result, candidate_zip_sha256=args.zip_sha256), indent=2, sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError, BadZipFile) as exc:
        sys.exit('audit refused: '+str(exc))
