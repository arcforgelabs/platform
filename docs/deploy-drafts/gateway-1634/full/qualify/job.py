"""One admitted hosted boot. No path arguments, guest credentials, retry or artifact."""
import json
import os
from pathlib import Path
import re
import resource
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile

import admit
import boot_tcg
import image
import result
import seed
from safeio import ENV, G, M, need, room

BASELINE = 'f7daf5908f1be0ea8169e9dfddd431b2237cdeae'


def prepare_iso(work, nonce, build_seed):
    directory = work/'seed'
    directory.mkdir(mode=0o700)
    build_seed(directory, nonce)
    names = {'user-data', 'meta-data', 'network-config'}
    need({p.name for p in directory.iterdir()} == names, 'unexpected seed entries')
    for name in names:
        st = (directory/name).lstat()
        need(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and 0 < st.st_size <= M, 'invalid seed entry')
    image.run(['/usr/bin/genisoimage', '-quiet', '-volid', 'cidata', '-joliet', '-rock', '-o',
               'seed.iso', 'seed'], work, 8*M, 30)


def limits():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (G, G))


def boot_once(work, build_seed, parse_serial):
    pin = boot_tcg.IMAGE_SHA
    qcow = image.authenticated(work, pin)
    boot_tcg.check_image(qcow)
    image.header(qcow)  # No backing file, encryption or external data files.
    room(work, 2*G)
    image.run(['/usr/bin/qemu-img', 'create', '-f', 'qcow2', '-F', 'qcow2', '-b', qcow.name,
               'disk.qcow2'], work, M)
    shutil.copyfile(boot_tcg.FIRMWARE/'OVMF_VARS_4M.fd', work/'vars.fd')
    nonce = secrets.token_hex(16)
    prepare_iso(work, nonce, build_seed)
    subprocess.run(boot_tcg.qemu_args(), cwd=work, env=dict(ENV, TMPDIR=str(work)),
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=boot_tcg.BOOT_LIMIT, preexec_fn=limits, check=True)
    boot_tcg.check_image(qcow)
    with (work/'serial.log').open('rb') as serial:
        return parse_serial(serial.read(M + 1), nonce)


def main():
    need(len(sys.argv) == 1, 'no arguments accepted')
    admit.hosted()
    head, run_id = os.environ['GITHUB_SHA'], os.environ['GITHUB_RUN_ID']
    need(re.fullmatch('[1-9][0-9]{0,19}', run_id), 'invalid run ID')
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=os.environ['RUNNER_TEMP'], prefix='stock-witness-1634-') as tmp:
        verdict = boot_once(Path(tmp), seed.build, result.parse)
    print(json.dumps(dict(schema='stock-witness-qualification-v1', scope='controls-only-not-a-role-receipt',
                          baseline=BASELINE, head=head, run_id=run_id, attempt=1,
                          image_sha256=boot_tcg.IMAGE_SHA, image_signer=image.IMAGE_SIGNER,
                          result=verdict), sort_keys=True, separators=(',', ':')))
    return 0 if verdict['qualified'] is True else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        # No child error, network response, traceback or partial guest output as evidence.
        sys.exit('Stock witness qualification refused: no verified receipt')
