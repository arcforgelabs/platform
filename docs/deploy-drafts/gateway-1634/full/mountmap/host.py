"""One hosted, non-root, image-only inspection; no optional inputs or downstream job."""
import json
import os
from pathlib import Path
import platform
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'stage')]
import image
import keyrings
import mount_map
from safeio import G, M, free, need

REF = 'refs/heads/proof/1634-image-mount-map-01'
REPO = 'arcforgelabs/platform'
REPO_ID = 1409878220
IMAGE_SHA = '7b90593f5532b49b7e3fe3d2743f0d1f0d822e5b07cebcd8e00c0df8069ecab9'


def creation(env, event):
    expected = dict(GITHUB_EVENT_NAME='push', GITHUB_REF=REF, GITHUB_RUN_ATTEMPT='1', GITHUB_RUN_NUMBER='1',
                    RUNNER_ENVIRONMENT='github-hosted', GITHUB_REPOSITORY=REPO, GITHUB_REPOSITORY_ID=str(REPO_ID))
    sha = env.get('GITHUB_SHA', '')
    repo = event['repository']
    need(all(env.get(k) == v for k,v in expected.items()) and re.fullmatch('[0-9a-f]{40}', sha)
         and re.fullmatch('[1-9][0-9]{0,19}', env.get('GITHUB_RUN_ID',''))
         and event['created'] is True and event['forced'] is False and event['deleted'] is False
         and event['before'] == '0'*40 and event['after'] == sha and event['ref'] == REF
         and repo['full_name'] == REPO and repo['id'] == REPO_ID and repo['private'] is True, 'route refused')


def admission():
    need(os.environ.get('GITHUB_EVENT_NAME') == 'push' and os.getuid() == os.geteuid() != 0,
         'requires hosted non-root push')
    with Path(os.environ['GITHUB_EVENT_PATH']).open('rb') as event:
        data = event.read(M+1)
    need(len(data) <= M, 'event too large')
    creation(os.environ, json.loads(data))
    release = platform.freedesktop_os_release()
    need((release['ID'], release['VERSION_ID'], platform.machine()) == ('ubuntu', '24.04', 'x86_64'), 'wrong runner')
    # No package install, private fallback, or PATH search. Fail before intake if the runner lacks a reader.
    for tool in (image.QEMU_IMG, '/usr/bin/gpgv', '/usr/sbin/sfdisk', '/usr/sbin/blkid', '/usr/sbin/debugfs'):
        need(Path(tool).is_file() and os.access(tool, os.X_OK), 'missing host reader')
    root = Path(os.environ['RUNNER_TEMP'])
    need(root.is_absolute() and root.resolve() == root and root.is_dir() and free(root) >= 10*G, 'scratch refused')
    return root


def receipt(table, sha, run_id):
    # Separate export boundary: never log raw tool output, fstab strings, filesystem labels or exception text.
    need(table.keys() == {'disk_guid','sector_size','disk_sectors','first_usable','last_usable','partitions',
                          'mounts','gpt_sha256'}, 'unexpected receipt fields')
    max_sector = 6*G//512
    def number(n, high):
        return type(n) is int and 1 <= n <= high
    def guid(s):
        return isinstance(s, str) and re.fullmatch('[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', s)
    need(guid(table['disk_guid']) and table['sector_size'] == 512 and type(table['sector_size']) is int
         and all(number(table[k], max_sector) for k in ('disk_sectors','first_usable','last_usable'))
         and re.fullmatch('[0-9a-f]{64}', table['gpt_sha256']), 'invalid receipt geometry')
    parts, mounts = table['partitions'], table['mounts']
    need(type(parts) is list and 3 <= len(parts) <= 4 and type(mounts) is list and len(mounts)==3, 'receipt counts')
    keys = {'slot','start','sectors','partuuid','type_guid'}
    for p in parts:
        need(p.keys()==keys and number(p['slot'],256) and number(p['start'],max_sector) and number(p['sectors'],max_sector)
             and guid(p['partuuid']) and guid(p['type_guid']), 'invalid receipt partition')
    for m,(target,fs) in zip(mounts, (('/','ext4'),('/boot','ext4'),('/boot/efi','vfat')), strict=True):
        need(m.keys()==keys|{'target','fstype'} and m['target']==target and m['fstype']==fs
             and any(all(type(m[k]) is type(p[k]) and m[k]==p[k] for k in keys) for p in parts), 'invalid receipt mount')
    need(re.fullmatch('[0-9a-f]{40}', sha) and re.fullmatch('[1-9][0-9]{0,19}', run_id), 'invalid run identity')
    result = json.dumps(dict(schema='gateway-1634-image-mount-map-v1', commit=sha, run_id=run_id,
                             image_sha256=IMAGE_SHA, signer=image.IMAGE_SIGNER, **table), sort_keys=True, separators=(',',':'))
    need(len(result) <= 4096, 'receipt too large')
    return result


def inspect(root):
    for ring in (keyrings.ARCHIVE,keyrings.CLOUD):
        keyrings.checked_bytes(Path(ring), anchor=True)
    with tempfile.TemporaryDirectory(prefix='mountmap-1634-', dir=root) as tmp:
        work = Path(tmp)
        qcow = image.authenticated_qcow(work, work, IMAGE_SHA)
        with image.converted_raw(work, qcow, IMAGE_SHA, converter=image.QEMU_IMG) as raw:
            table = mount_map.inspect_raw(work, raw)
    return receipt(table, os.environ['GITHUB_SHA'], os.environ['GITHUB_RUN_ID'])


def main(argv):
    need(argv in (['admit'], ['inspect']), 'unknown phase')
    os.umask(0o077)
    root = admission()
    if argv == ['inspect']:
        print(inspect(root))


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except Exception:
        sys.exit('image mount map refused')
