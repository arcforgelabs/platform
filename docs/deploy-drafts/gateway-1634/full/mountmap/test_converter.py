"""Offline converter handoff: local fake APT transport, real data-only deb extraction."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'stage'))
import converter
from refusal import Refusal


def script(path, body):
    path.write_text('#!/bin/sh\nset -eu\n' + body)
    path.chmod(0o700)


class ConverterTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.work = self.base/'work'
        self.work.mkdir()
        self.native = self.base/'native'
        self.apt = self.base/'apt-fixture'
        self.deb = self.base/'reader.deb'
        self.status = self.base/'status'
        self.status.write_text('synthetic host status\n')
        self.enterContext(patch.object(converter, 'QEMU_IMG', str(self.native)))
        self.enterContext(patch.object(converter, 'APT', str(self.apt)))  # never run real apt-get
        self.enterContext(patch.object(converter, 'STATUS', self.status))
        self.enterContext(patch('safeio.free', return_value=16*converter.G))
        self.keys = self.enterContext(patch.object(converter.keyrings, 'checked_bytes'))
        self.enterContext(patch.dict(os.environ, {'APT_CONFIG': '/bogus', 'https_proxy': 'must-not-inherit'}))
        # Exercise the actual generated APT configuration with the *offline*
        # config reader. Package acquisition itself is always a fixture copy.
        script(self.apt, f'''
test -z "${{https_proxy+x}}"
test "$APT_CONFIG" = "$PWD/apt.conf"
eval "$(/usr/bin/apt-config shell SRC Dir::Etc::sourcelist/f PARTS Dir::Etc::parts/d STATUS Dir::State::status/f AR Dir::Cache::archives/d)"
test "$SRC" = "$PWD/sources.list"
test "$PARTS" = "$PWD/empty/"
test "$STATUS" = "$PWD/dpkg/status"
test "$AR" = "$PWD/archives/"
cmp "$STATUS" '{self.status}'
test "$(wc -l < "$SRC")" -eq 3
test "$(grep -Fc 'signed-by=/run/gateway-1634-keyrings/ubuntu-archive-keyring.gpg] https://' "$SRC")" -eq 3
case " $* " in
  *' update '*) exit 0;;
  *' --print-uris '*) echo "'https://archive.ubuntu.com/ubuntu/reader.deb' reader.deb $(wc -c < '{self.deb}') SHA256:fixture";;
  *' --download-only '*' install qemu-utils '*) cp '{self.deb}' "$AR/reader.deb";;
  *) exit 33;;
esac
''')

    def refuse(self, expected):
        with self.assertRaises(Refusal) as refused, converter.prepared(self.work):
            self.fail('unverified reader handed to caller')
        self.assertEqual(refused.exception.code, expected)
        self.assertEqual(list(self.work.iterdir()), [])

    def test_native_preferred_but_bad_native_not_replaced(self):
        script(self.native, 'test "$1" = --version\ntest -z "${https_proxy+x}"\necho "qemu-img version 8.2"\n')
        with converter.prepared(self.work) as tool:
            self.assertEqual(tool, str(self.native))
        script(self.native, 'echo "not a converter"\n')
        self.refuse('converter-check')
        self.keys.assert_not_called()

    def test_untrusted_anchor_stops_before_resolving(self):
        self.keys.side_effect = ValueError('private diagnostic')
        self.refuse('converter-repository')
        self.keys.assert_called_once_with(Path(converter.keyrings.ARCHIVE), anchor=True)

    def test_rejected_repository_and_overbudget_plan(self):
        script(self.apt, 'echo "private diagnostic" >&2; exit 2\n')
        self.refuse('converter-repository')
        script(self.apt, '''case " $* " in
  *' update '*) exit 0;;
  *' --print-uris '*) echo "'https://archive.ubuntu.com/ubuntu/b.deb' b.deb 134217729 SHA256:fixture";;
  *) touch ../unexpected-fetch; exit 1;; esac\n'''.replace('../unexpected-fetch', str(self.base/'unexpected-fetch')))
        self.refuse('converter-download')
        self.assertFalse((self.base/'unexpected-fetch').exists())

    def test_invalid_deb_refuses_extraction(self):
        self.deb.write_bytes(b'not a deb')
        self.refuse('converter-extract')

    def package(self, reader):
        package = self.base/'package'
        (package/'DEBIAN').mkdir(parents=True)
        (package/'DEBIAN/control').write_text('Package: reader-fixture\nVersion: 1\nArchitecture: all\n'
                                             'Maintainer: Fixture <nobody@example.invalid>\n'
                                             'Installed-Size: 16\nDescription: offline private reader\n')
        (package/'usr/bin').mkdir(parents=True)
        script(package/'usr/bin/qemu-img', reader)
        subprocess.run(['/usr/bin/dpkg-deb', '--build', package, self.deb], env=converter.ENV,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=10)

    def test_nonworking_private_executable_not_handed_off(self):
        self.package('exit 11\n')
        self.refuse('converter-check')

    def test_private_executable_and_lifetime(self):
        self.package('''case "$LD_LIBRARY_PATH" in */root/usr/lib/x86_64-linux-gnu:*) ;; *) exit 4;; esac
case "$1" in --version) echo 'qemu-img version 8.2';; --selected) echo "$2";; *) exit 3;; esac\n''')
        with converter.prepared(self.work) as tool:
            self.assertTrue(Path(tool).is_relative_to(self.work))
            self.assertEqual(subprocess.check_output([tool, '--selected', 'one argument'], env=converter.ENV),
                             b'one argument\n')
            self.assertFalse(any(self.work.rglob('*.deb')))
        self.assertFalse(Path(tool).exists())
        self.assertEqual(list(self.work.iterdir()), [])
