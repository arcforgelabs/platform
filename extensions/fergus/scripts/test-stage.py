import gzip
import importlib.util
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

spec = importlib.util.spec_from_file_location('stage', Path(__file__).with_name('stage-release.py'))
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)

# A made-up deny list with a fixed test key: test data, never real names.
_spec = importlib.util.spec_from_file_location(
    'denylist', Path(__file__).resolve().parents[3] / 'scripts' / 'public-guard' / 'denylist.py')
denylist = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(denylist)
_KEY = bytes.fromhex('00' * 32)
DENY = denylist.Matcher(_KEY, frozenset(denylist.digest(_KEY, t) for t in ('Acme Dental', 'globex earthmovers')))

class StageTests(unittest.TestCase):
    def test_private_profiles_and_customer_defaults_are_rejected(self):
        for name, content in [('ACCOUNT.md', 'private mapping'), ('README.md', 'https://field.' + 'globexearthmovers.test')]:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / name).write_text(content)
                with self.assertRaises(ValueError): stage.validate(root, DENY)

    def test_denied_names_in_paths_are_rejected_without_disclosure(self):
        for name in ('acme-dental.md', 'skills/Acme/Dental/notes.md'):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('generic notes')
                with self.assertRaises(ValueError) as caught:
                    stage.validate(root, DENY)
                self.assertNotIn('acme', str(caught.exception).lower())
                self.assertNotIn(name, str(caught.exception))

    def test_wrapped_denied_names_are_rejected_without_disclosure(self):
        for content in ('Acme\nDental', 'Acme\r\nDental', 'Acme\n\nDental'):
            with self.subTest(content=content), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / 'README.md').write_text(content)
                with self.assertRaises(ValueError) as caught:
                    stage.validate(root, DENY)
                self.assertNotIn('acme', str(caught.exception).lower())
                self.assertTrue(caught.exception.__suppress_context__)

    def test_compressed_wrapped_denied_names_are_rejected(self):
        for content in (b'Acme\nDental', b'Acme\r\nDental', b'Acme\n\nDental'):
            for archive_type in ('gzip', 'zip'):
                with self.subTest(content=content, archive=archive_type), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    if archive_type == 'gzip':
                        (root / 'notes.gz').write_bytes(gzip.compress(content))
                    else:
                        with zipfile.ZipFile(root / 'notes.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
                            archive.writestr('notes.md', content)
                    with self.assertRaises(ValueError) as caught:
                        stage.validate(root, DENY)
                    self.assertNotIn('acme', str(caught.exception).lower())
                    self.assertTrue(caught.exception.__suppress_context__)

    def test_fine_grained_token_is_rejected_without_disclosure(self):
        token = 'github' + '_pat_' + 'A1' * 35
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'README.md').write_text(token)
            with self.assertRaises(ValueError) as caught:
                stage.validate(root, DENY)
            self.assertNotIn(token, str(caught.exception))

    def test_blank_template_is_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'ACCOUNT.template.md').write_text('# Account\n\nLocation ID:\n')
            stage.validate(root, DENY)

    def test_binary_and_archive_contents_and_member_names_are_checked(self):
        for filename, member, content in (
            ('blob.bin', None, b'\0made by Acme Dental\0'),
            ('bundle.zip', 'acme-dental.md', b'generic notes'),
            ('bundle.zip', 'notes.md', b'Acme Dental'),
        ):
            with self.subTest(member=member), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                path = root / filename
                if member:
                    with zipfile.ZipFile(path, 'w') as archive:
                        archive.writestr(member, content)
                else:
                    path.write_bytes(content)
                with self.assertRaises(ValueError) as caught:
                    stage.validate(root, DENY)
                self.assertNotIn('acme', str(caught.exception).lower())

    def test_unreadable_archive_errors_do_not_disclose_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'acme-dental.zip').write_bytes(b'PK\x03\x04broken')
            with self.assertRaisesRegex(ValueError, 'could not complete') as caught:
                stage.validate(root, DENY)
            self.assertNotIn('acme', str(caught.exception).lower())
            self.assertTrue(caught.exception.__suppress_context__)

    def test_forbidden_paths_are_never_disclosed(self):
        for name in ('private-profiles/acme-dental.md', 'Acme Dental/ACCOUNT.md',
                     'Acme Dental/link'):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.name == 'link':
                    path.symlink_to(root / 'missing')
                else:
                    path.write_text('generic notes')
                with self.assertRaises(ValueError) as caught:
                    stage.validate(root, DENY)
                self.assertNotIn('acme', str(caught.exception).lower())

    def test_stage_entrypoint_checks_copied_payload_before_provenance(self):
        guard = stage._leak_guard()
        for unsafe in (False, True):
            with self.subTest(unsafe=unsafe), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / 'source'
                root.mkdir()
                for name in ('README.md', 'LICENSE'):
                    (root / name).write_text('generic notes')
                (root / 'package.json').write_text(json.dumps({'name': '@example/plugin', 'version': '1.0.0'}))
                (root / 'openclaw.plugin.json').write_text('{}')
                (root / 'lib').mkdir()
                (root / 'lib/cli.js').write_text('console.log("hello")')
                (root / 'skills').mkdir()
                if unsafe:
                    (root / 'skills/acme-dental.md').write_text('generic notes')
                output = Path(tmp) / 'stage'
                with patch.object(stage, 'ROOT', root), \
                     patch.object(stage, '_deny_matcher', return_value=DENY), \
                     patch.object(stage, '_leak_guard', return_value=guard), \
                     patch.object(stage.subprocess, 'check_output', side_effect=['', '0' * 40]), \
                     redirect_stdout(io.StringIO()):
                    if unsafe:
                        with self.assertRaises(ValueError):
                            stage.stage(output)
                        self.assertFalse((output / 'PROVENANCE.json').exists())
                    else:
                        stage.stage(output)
                        self.assertTrue((output / 'PROVENANCE.json').is_file())

    def test_no_deny_key_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'README.md').write_text('fine')
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaisesRegex(ValueError, 'PLATFORM_DENY_KEY is not set'):
                    stage.validate(root)

    def test_symlinks_cannot_smuggle_private_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'link').symlink_to('/etc/passwd')
            with self.assertRaises(ValueError): stage.validate(root, DENY)

if __name__ == '__main__': unittest.main()
