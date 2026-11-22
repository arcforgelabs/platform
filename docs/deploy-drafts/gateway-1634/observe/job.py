"""One hosted observation only. No CLI paths, destinations, optional boot, or retry."""
import base64
import gzip
import json
import os
from pathlib import Path
import re
import resource
import shutil
import subprocess
import sys
import tempfile

from admit import hosted
from image import authenticated, extract, run, CLOUD, IMAGE_SIGNER
from probe import need
from receipt import disk_rows, serial_rows, records
from safeio import ENV, G, M, digest, room

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'guest'))
import boot_tcg
import prepare

BASELINE = 'b64268c43544f711e35c4dc3ef69820e70564f24'


def seed(path):
    prepare.seed(path)  # Unchanged manifest, payload, setup and original command.
    user = path/'user-data'
    config = json.loads(user.read_text().removeprefix('#cloud-config\n'))
    script = '/run/rehearsal/probe.py'
    cmd = ['/usr/bin/python3', '-I', script]
    need(config['runcmd'] == [['/usr/bin/python3','-I','/run/rehearsal/guest.py']])
    config['write_files'].append(dict(path=script, permissions='0600', encoding='gz+b64',
        content=base64.b64encode(gzip.compress((HERE/'probe.py').read_bytes(), mtime=0)).decode()))
    config['runcmd'] = ['set -e', cmd + ['pre'], *config['runcmd'], cmd + ['post']]
    user.write_text('#cloud-config\n'+json.dumps(config)+'\n')


def observe(work):
    pin = boot_tcg.IMAGE_SHA
    qcow = authenticated(work, pin)
    raw, offset = extract(work, qcow, pin)
    disk = disk_rows(raw, offset)
    raw.unlink()
    boot_tcg.check_image(qcow)
    room(work, 2*G)
    run(['/usr/bin/qemu-img','create','-f','qcow2','-F','qcow2','-b',qcow.name,'disk.qcow2'], work, M)
    shutil.copyfile(boot_tcg.FIRMWARE/'OVMF_VARS_4M.fd', work/'vars.fd')
    seed(work/'seed')
    run(['/usr/bin/genisoimage','-quiet','-volid','cidata','-joliet','-rock','-o','seed.iso','seed'],work,8*M)
    def limits():
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_FSIZE, (G, G))
    subprocess.run(boot_tcg.qemu_args(), cwd=work, env=dict(ENV, TMPDIR=str(work)), stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=boot_tcg.BOOT_LIMIT,
                   preexec_fn=limits, check=True)
    boot_tcg.check_image(qcow)
    with (work/'serial.log').open('rb') as log:
        phases = serial_rows(log.read(M+1), boot_tcg.PASS)
    return list(records(disk, phases))


def main():
    need(len(sys.argv) == 1)
    hosted()
    head = os.environ['GITHUB_SHA']
    run_id = os.environ['GITHUB_RUN_ID']
    need(re.fullmatch('[a-f0-9]{40}', head) and re.fullmatch('[1-9][0-9]{0,19}', run_id))
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=os.environ['RUNNER_TEMP'], prefix='parent-1634-') as tmp:
        rows = observe(Path(tmp))
    proof = dict(schema='fixture-parents-v1', scope='original-smoke-not-production', baseline=BASELINE,
                 head=head, run_id=run_id, attempt=1, image_sha256=boot_tcg.IMAGE_SHA,
                 keyring_sha256=digest(Path(CLOUD)), image_signer=IMAGE_SIGNER, paths=rows)
    body = json.dumps(proof, separators=(',',':'), sort_keys=True)
    need(len(body) <= 24*1024)
    print(body)


if __name__ == '__main__':
    main()
