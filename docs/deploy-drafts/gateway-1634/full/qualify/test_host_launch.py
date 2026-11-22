"""Exercise the real host sequencing and reducer with inert substitutes at the transfer/VM edges."""
from contextlib import ExitStack, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import boot_tcg
import image
import job
import safeio


class Launch(unittest.TestCase):
    def test_refuses_image_before_transfer_when_sums_ambiguous(self):
        row = (boot_tcg.IMAGE_SHA+' *'+image.NAME+'\n').encode()
        for sums in [row+row, row.replace(b'7', b'0'), b'']:
            with tempfile.TemporaryDirectory() as d, patch.object(image, 'signed') as verify:
                def fetch(url, path, cap, hosts):
                    self.assertEqual(url, image.BASE+path.name)
                    self.assertEqual(hosts, {'cloud-images.ubuntu.com'})
                    self.assertIn(path.name, ('SHA256SUMS', 'SHA256SUMS.gpg'))
                    path.write_bytes(sums if path.name == 'SHA256SUMS' else b'fixture')
                with patch.object(image, 'fetch', side_effect=fetch), self.assertRaises(ValueError):
                    image.authenticated(Path(d), boot_tcg.IMAGE_SHA)
                verify.assert_called_once()

    def test_one_boot_receipt_and_failure_paths(self):
        for scenario in ['qualified', 'refused', 'stale', 'oversize', 'unclean', 'changed', 'low-disk']:
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as d, ExitStack() as s:
                root = Path(d)
                (root/'OVMF_VARS_4M.fd').write_bytes(b'fixture-vars')
                payload = bytearray(104)
                payload[:4] = b'QFI\xfb'
                struct.pack_into('>IQIIQI', payload, 4, 3, 0, 0, 16, 1024*1024, 0)
                pin = hashlib.sha256(payload).hexdigest()
                # Synthetic capacity for this 104-byte fixture; exercise the actual floor predicate.
                s.enter_context(patch.object(safeio, 'free', return_value=(1 if scenario=='low-disk' else 10)*job.G))
                nonce = 'a'*32
                s.enter_context(patch.object(boot_tcg, 'FIRMWARE', root))
                s.enter_context(patch.object(boot_tcg, 'IMAGE_SHA', pin))
                def stage(work, expected):
                    self.assertEqual(pin, expected)
                    path = work/image.NAME
                    path.write_bytes(payload)
                    return path
                s.enter_context(patch.object(image, 'authenticated', side_effect=stage))
                s.enter_context(patch.object(job.secrets, 'token_hex', return_value=nonce))
                def command(cmd, work, cap, *args):
                    if cmd[0] == '/usr/bin/qemu-img':
                        self.assertEqual(cmd[1:], ['create','-f','qcow2','-F','qcow2','-b',image.NAME,'disk.qcow2'])
                    else:
                        self.assertEqual(cmd, ['/usr/bin/genisoimage','-quiet','-volid','cidata','-joliet','-rock',
                                               '-o','seed.iso','seed'])
                        self.assertEqual({p.name for p in (work/'seed').iterdir()}, {'user-data','meta-data','network-config'})
                s.enter_context(patch.object(image, 'run', side_effect=command))
                def fake_vm(args, *, cwd, env, stdin, stdout, stderr, timeout, preexec_fn, check):
                    self.assertEqual(args, boot_tcg.qemu_args())
                    self.assertEqual(args[args.index('-nic')+1], 'none')
                    self.assertEqual(args[args.index('-machine')+1], 'q35,accel=tcg')
                    self.assertEqual(env, dict(job.ENV, TMPDIR=str(cwd)))
                    self.assertEqual((stdin,stdout,stderr), (subprocess.DEVNULL,)*3)
                    self.assertEqual((timeout, preexec_fn, check), (1200, job.limits, True))
                    status = 'ok.loaded.loaded.restart-seen.controls-seen'
                    if scenario=='refused': status = 'refused.untested.untested.untested.untested'
                    token = 'b'*32 if scenario=='stale' else nonce
                    prefix = b'x'*job.M if scenario=='oversize' else b'PRIVATE NOISE'
                    (cwd/'serial.log').write_bytes(prefix+b'\n'+f'STOCK_1634_QUAL {token} {status}\n'.encode())
                    if scenario=='unclean': raise subprocess.CalledProcessError(1,args)
                    if scenario=='changed': (cwd/image.NAME).write_bytes(b'changed')
                vm = s.enter_context(patch.object(job.subprocess, 'run', side_effect=fake_vm))
                s.enter_context(patch.object(job.admit, 'hosted'))
                s.enter_context(patch.object(job.sys, 'argv', ['job.py']))
                s.enter_context(patch.dict(os.environ, GITHUB_SHA='b'*40, GITHUB_RUN_ID='4', RUNNER_TEMP=d))
                original = os.umask(0o077)
                s.callback(os.umask, original)
                out = s.enter_context(redirect_stdout(io.StringIO()))
                if scenario in ('qualified','refused'):
                    self.assertEqual(job.main(), int(scenario=='refused'))
                    self.assertEqual(json.loads(out.getvalue())['result']['qualified'], scenario=='qualified')
                    self.assertNotIn('PRIVATE NOISE', out.getvalue())
                else:
                    error = subprocess.CalledProcessError if scenario=='unclean' else ValueError
                    with self.assertRaises(error): job.main()
                    self.assertFalse(out.getvalue())
                if scenario=='low-disk': vm.assert_not_called()
                else: vm.assert_called_once()
                self.assertEqual(list(root.iterdir()), [root/'OVMF_VARS_4M.fd'])
