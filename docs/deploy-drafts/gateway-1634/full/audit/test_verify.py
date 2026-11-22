"""Synthetic offline contracts: real gpgv, xz, local-only apt simulation and dpkg-deb."""
import hashlib
import json
import lzma
import shlex
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import apt_pkg
import signed
import verify


def sha(b):
    return hashlib.sha256(b).hexdigest()


def encode(obj):
    return (json.dumps(obj, indent=2, sort_keys=True)+'\n').encode()


class Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        apt_pkg.init_system()
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cls.home = root/'key'
        cls.home.mkdir(mode=0o700)
        cls.gpg = ['gpg', '--no-options', '--homedir', str(cls.home), '--batch', '--pinentry-mode', 'loopback', '--passphrase', '']
        subprocess.run(cls.gpg + ['--quick-generate-key', 'Synthetic fixture <audit@example.invalid>', 'ed25519', 'sign', '0'],
                       check=True, stderr=subprocess.DEVNULL)
        cls.addClassCleanup(subprocess.run, ['gpgconf', '--homedir', cls.home, '--kill', 'gpg-agent'], check=True)
        cls.ring = root/'fixture.gpg'
        cls.ring.write_bytes(subprocess.check_output(cls.gpg+['--export']))
        keylist = subprocess.check_output(cls.gpg+['--with-colons','--list-keys'], stderr=subprocess.DEVNULL).decode()
        cls.signer = next(line.split(':')[9] for line in keylist.splitlines() if line.startswith('fpr:'))
        cls.data = {}
        rows = []
        for pkg in ('fixture', 'cloudflared'):
            arch = 'amd64'
            ctrl = f'Package: {pkg}\nVersion: 1\nArchitecture: {arch}\nMaintainer: Fixture <test@example.invalid>\nDescription: inert\n'
            d = root/pkg/'DEBIAN'
            d.mkdir(parents=True)
            (d/'control').write_text(ctrl)
            basename = f'{pkg}_1_{arch}.deb'
            deb = root/basename
            subprocess.run(['dpkg-deb', '--build', '--root-owner-group', d.parent, deb], check=True, stdout=subprocess.DEVNULL)
            b = deb.read_bytes()
            if pkg == 'fixture':
                cls.filename = basename
                cls.data['ubuntu/'+basename] = b
                pool = 'pool/main/f/fixture/'+basename
                size = len(b)
                rows.append(f'{ctrl}Filename: {pool}\nSHA256: {sha(b)}\nSize: {size}\n\n')
                lockrow = dict(name=pkg, version='1', architecture=arch, sha256=sha(b))
            else:
                cls.cf = basename
                cls.data['release/'+basename] = b
                asset = dict(kind='packages', name=pkg, version='1', url='https://example.invalid/'+basename, sha256=sha(b))
        # A second signed package is NOT requested, to distinguish exact solving from simply offering all locked files.
        more = rows[0].replace('fixture', 'extra').replace('/f/', '/e/')
        plain = ''.join(rows+[more]).encode()
        xz = lzma.compress(plain)
        idx = 'main/binary-amd64/Packages'
        cls.encoded_index = 'provenance/resolute_main_Packages.xz'
        cls.data[cls.encoded_index] = xz
        clear = ('Suite: resolute\nCodename: resolute\nOrigin: Ubuntu\nArchitectures: amd64\nComponents: main\n'
                 'Date: Sun, 08 Nov 2026 00:29:29 UTC\nSHA256:\n'
                 f' {sha(plain)} {len(plain)} {idx}\n {sha(xz)} {len(xz)} {idx}.xz\n').encode()
        sig = subprocess.check_output(cls.gpg + ['--clearsign'], input=clear)
        cls.data['provenance/resolute_InRelease'] = sig
        cls.pockets = {'resolute':sha(sig)}
        record = dict(pocket='resolute', component='main', index=signed.BASE+'dists/resolute/'+idx+'.xz',
                      index_sha256=sha(xz), index_size=len(xz), expanded_sha256=sha(plain), expanded_size=len(plain), inrelease_sha256=sha(sig))
        cls.status = b'Package: installed\nStatus: install ok installed\nVersion: 1\nArchitecture: amd64\nDescription: test\n\n'
        cls.data['ubuntu/image-dpkg-status'] = cls.status
        image = verify.inputs.IMAGE
        cls.plan = dict(assets={cls.cf:asset}, role_apt_names=['fixture'], base_requirements=[], image_sha256=image)
        sums = (image+' *'+signed.IMAGE_NAME+'\n').encode()
        cls.data['provenance/SHA256SUMS'] = sums
        cls.data['provenance/SHA256SUMS.gpg'] = subprocess.check_output(cls.gpg + ['--detach-sign'], input=sums)
        lock = dict(suite='resolute', image_sha256=image, status_sha256=sha(cls.status), architecture='amd64', debs={cls.filename:lockrow})
        cls.data['ubuntu/ubuntu.lock.json'] = encode(lock)
        meta = dict(ubuntu_debs={cls.filename:dict(record, url=signed.BASE+pool, size=size)}, indices=[record],
                    plan_sha256=sha(encode(cls.plan)), lock_sha256=sha(encode(lock)), snapshot_utc=signed.STAMP,
                    requirements=['fixture'], release_files={cls.cf:dict(url=asset['url'], sha256=asset['sha256'])},
                    image=dict(sha256=image, url=signed.IMAGE_URL, signer=cls.signer, status_sha256=sha(cls.status)))
        cls.data['provenance/candidate.json'] = encode(meta)

    def audit(self, updates=None, status=None, signer=None, pockets=None, mark=lambda _: None):
        data = dict(self.data, **(updates or {}))
        with tempfile.TemporaryDirectory() as tmp, patch.object(signed, 'POCKETS', pockets or self.pockets), patch.object(signed, 'COMPONENTS', ('main',)):
            root = Path(tmp)
            work = root/'work'
            work.mkdir()
            src = root/'entry'
            archive = root/'fixture.zip'
            with ZipFile(archive, 'x') as z:
                for k, v in data.items():
                    src.write_bytes(v)
                    z.write(src,k)
            verify.unpack(archive, work, self.plan, signed.digest(archive))
            return verify.review(work, self.plan, status or sha(self.status), self.ring, self.ring, signer or self.signer, mark)

    def test_signed_exact_delta(self):
        seen = []
        self.assertEqual(self.audit(mark=seen.append)['lock_sha256'], sha(self.data['ubuntu/ubuntu.lock.json']))
        self.assertEqual(seen, ['inventory', 'release', 'indexes', 'apt-index', 'apt-local', 'provenance', 'deb-check'])

    def test_provisioned_control_reader(self):
        # Exercise the real no-newline dpkg-deb --show contract. Restrict PATH
        # to fixture-relevant executables supplied by the requested packages;
        # an installed host's Essential packages must not mask a missing rm.
        sh = Path(__file__).with_name('sandbox.sh').read_text().splitlines()
        install, = (shlex.split(line) for line in sh if '--no-install-recommends install ' in line)
        selected = set(install[install.index('install')+1:])
        owners = {'tar':'tar', 'rm':'coreutils', 'dpkg-deb':'dpkg', 'dpkg':'dpkg', 'git':'git', 'apt-get':'apt'}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tools, cache = root/'bin', root/'tmp'
            tools.mkdir(); cache.mkdir()
            for cmd, owner in owners.items():
                if owner in selected:
                    (tools/cmd).symlink_to('/usr/bin/'+cmd)
            with patch.dict(verify.inputs.ENV, PATH=str(tools), TMPDIR=str(cache)):
                self.assertEqual(self.audit()['lock_sha256'], sha(self.data['ubuntu/ubuntu.lock.json']))
            self.assertEqual(list(cache.iterdir()), [])

    def test_image_status_not_self_attested(self):
        with self.assertRaisesRegex(ValueError, 'independent image'):
            self.audit(status='0'*64)

    def test_real_signatures_and_cloud_identity(self):
        with self.assertRaisesRegex(ValueError, 'wrong image signer'):
            self.audit(signer='A'*40)
        with self.assertRaises(subprocess.CalledProcessError):
            self.audit({'provenance/SHA256SUMS':b'unsigned'})
        bad = self.data['provenance/resolute_InRelease'].replace(b'Origin: Ubuntu', b'Origin: Forged')
        with self.assertRaises(subprocess.CalledProcessError):
            self.audit({'provenance/resolute_InRelease':bad}, pockets={'resolute':sha(bad)})

    def test_signed_index_chain(self):
        with self.assertRaisesRegex(ValueError, 'dated snapshot'):
            self.audit(pockets={'resolute':'0'*64})
        with self.assertRaisesRegex(ValueError, 'Packages size/hash'):
            self.audit({self.encoded_index:b'not the signed xz'})
        with self.assertRaisesRegex(ValueError, 'size/digest mismatch'):
            self.audit({'ubuntu/'+self.filename:b'changed'})

    def test_extra_signed_package_not_requested(self):
        lockfile = 'ubuntu/ubuntu.lock.json'
        lock = json.loads(self.data[lockfile])
        new = self.filename.replace('fixture', 'extra')
        lock['debs'][new] = dict(lock['debs'][self.filename], name='extra')
        with self.assertRaisesRegex(ValueError, 'exact offline APT selection'):
            self.audit({lockfile:encode(lock), 'ubuntu/'+new:self.data['ubuntu/'+self.filename]})

    def test_duplicate_or_unlisted_input(self):
        with self.assertRaisesRegex(ValueError, 'duplicate JSON'):
            self.audit({'ubuntu/ubuntu.lock.json':b'{"suite":1,"suite":2}'})
        with self.assertRaisesRegex(ValueError, 'unexpected ZIP member'):
            self.audit({'../entry':b'not admitted'})

    def test_origin_disagreement(self):
        key = 'provenance/candidate.json'
        meta = json.loads(self.data[key])
        meta['ubuntu_debs'][self.filename]['url'] = 'https://example.invalid/substitute'
        with self.assertRaisesRegex(ValueError, 'provenance disagrees'):
            self.audit({key:encode(meta)})


if __name__ == '__main__':
    unittest.main()
