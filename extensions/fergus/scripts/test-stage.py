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
VERSION = '2026.12.1'
COMMIT = '0' * 40

def fixture(root):
    root.mkdir()
    for name in ('README.md', 'LICENSE'):
        (root / name).write_text('generic notes')
    (root / 'package.json').write_text(json.dumps({
        'name': '@example/plugin', 'version': '1.0.0',
        'devDependencies': {'openclaw': VERSION},
        'openclaw': {'build': {'openclawVersion': VERSION, 'pluginSdkVersion': VERSION}}}))
    (root / 'openclaw.plugin.json').write_text(json.dumps({'version': '1.0.0'}))
    (root / 'package-lock.json').write_text(json.dumps({'packages': {
        '': {'devDependencies': {'openclaw': VERSION}},
        'node_modules/openclaw': {'version': VERSION}}}))
    for directory in ('src', 'skills', 'scripts', 'assets', 'node_modules/openclaw/dist/plugin-sdk'):
        (root / directory).mkdir(parents=True)
    icon = Path(__file__).resolve().parents[1] / 'assets/icon.png'
    (root / 'assets/icon.png').write_bytes(icon.read_bytes())
    (root / 'src/index.ts').write_text('export {};')
    (root / 'scripts/stage-release.py').write_text('# synthetic build owner')
    (root / 'tsconfig.json').write_text('{}')
    host = root / 'node_modules/openclaw'
    (host / 'package.json').write_text(json.dumps({
        'name': 'openclaw', 'version': VERSION,
        'exports': {'./plugin-sdk/plugin-entry': {
            'types': './dist/plugin-sdk/plugin-entry.d.ts'}}}))
    (host / 'dist/plugin-sdk/plugin-entry.d.ts').write_text('export {};')

def compile_fixture(*args, **kwargs):
    lib = stage.ROOT / 'lib'
    lib.mkdir()
    (lib / 'cli.js').write_text('console.log("hello")')

def receipt_fixture(root):
    with patch.object(stage, 'ROOT', root), \
         patch.object(stage, '_commit', return_value=COMMIT), \
         patch.object(stage.subprocess, 'run', side_effect=compile_fixture), \
         patch.dict(os.environ, {}, clear=True):
        stage.build()

class KeyQualificationTests(unittest.TestCase):
    def test_clean_and_private_payload_use_same_matcher_without_disclosure(self):
        output = io.StringIO()
        with redirect_stdout(output):
            stage.qualify_key(DENY, ['Acme Dental'])
        self.assertIn('clean accepted; private payload rejected', output.getvalue())
        self.assertNotIn('Acme', output.getvalue())

    def test_entrypoint_qualifies_before_staging(self):
        calls = []
        with patch.object(stage, 'qualify_key', side_effect=lambda: calls.append('qualify')), patch.object(stage, 'stage', side_effect=lambda output: calls.append('stage')):
            stage.main(['--output', '/unused-output'])
        self.assertEqual(calls, ['qualify', 'stage'])

    def test_entrypoint_never_stages_after_failed_qualification(self):
        with patch.object(stage, 'qualify_key', side_effect=ValueError('proof failed')), patch.object(stage, 'stage') as assemble:
            with self.assertRaisesRegex(ValueError, 'proof failed'):
                stage.main(['--output', '/unused-output'])
        assemble.assert_not_called()

    def test_secretless_build_does_not_load_key(self):
        with patch.object(stage, 'qualify_key') as qualify, patch.object(stage, 'build') as build:
            stage.main(['--build'])
        qualify.assert_not_called()
        build.assert_called_once_with()

    def test_no_matching_private_term_refuses(self):
        with self.assertRaisesRegex(ValueError, 'no matching private term'):
            stage.qualify_key(DENY, ['generic notes'])

    def test_disabled_scanner_cannot_report_a_pass(self):
        with patch.object(stage, 'validate'), self.assertRaisesRegex(
                ValueError, 'accepted an unsafe payload'):
            stage.qualify_key(DENY, ['Acme Dental'])

    def test_unrelated_unsafe_scan_failure_is_not_denial_proof(self):
        with patch.object(stage, 'validate', side_effect=[None, ValueError('scan failed')]):
            with self.assertRaisesRegex(ValueError, 'scan failed'):
                stage.qualify_key(DENY, ['Acme Dental'])

    def test_clean_failure_stops_before_unsafe_test(self):
        with patch.object(stage, 'validate', side_effect=ValueError('clean failed')) as scan:
            with self.assertRaisesRegex(ValueError, 'clean failed'):
                stage.qualify_key(DENY, ['Acme Dental'])
        self.assertEqual(scan.call_count, 1)

    def test_private_fixture_is_removed_on_refusal(self):
        paths = []
        def scan(root, deny):
            paths.append(root)
            if len(paths) == 2:
                raise ValueError('scan failed')
        with patch.object(stage, 'validate', side_effect=scan):
            with self.assertRaises(ValueError):
                stage.qualify_key(DENY, ['Acme Dental'])
        self.assertTrue(paths)
        self.assertFalse(paths[0].exists())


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
                fixture(root)
                receipt_fixture(root)
                if unsafe:
                    (root / 'skills/acme-dental.md').write_text('generic notes')
                output = Path(tmp) / 'stage'
                with patch.object(stage, 'ROOT', root), \
                     patch.object(stage, '_deny_matcher', return_value=DENY), \
                     patch.object(stage, '_leak_guard', return_value=guard), \
                     patch.object(stage, '_commit', return_value=COMMIT), \
                     patch.object(stage.subprocess, 'check_output', return_value=''), \
                     patch.object(stage.subprocess, 'run') as compiler, \
                     patch.dict(os.environ, {'PLATFORM_DENY_KEY': 'synthetic-not-a-real-key'}), \
                     redirect_stdout(io.StringIO()):
                    if unsafe:
                        with self.assertRaises(ValueError):
                            stage.stage(output)
                        self.assertFalse((output / 'PROVENANCE.json').exists())
                    else:
                        stage.stage(output)
                        self.assertTrue((output / 'PROVENANCE.json').is_file())
                        provenance = json.loads((output / 'PROVENANCE.json').read_text())
                        self.assertIn('assets/icon.png', provenance['files'])
                        package = json.loads((output / 'package.json').read_text())
                        self.assertIn('assets/icon.png', package['files'])
                        self.assertEqual(provenance['buildReceipt'],
                                         json.loads((root / stage.RECEIPT).read_text()))
                        for name, digest in provenance['files'].items():
                            self.assertEqual(stage.hashlib.sha256((output / name).read_bytes()).hexdigest(), digest)
                    compiler.assert_not_called()

    def test_stage_refuses_bad_metadata_before_output_or_key_access(self):
        cases = [
            ('openclaw.plugin.json', ['version'], '1.0.1'),
            ('openclaw.plugin.json', ['version'], 'latest'),
            ('package.json', ['version'], '^1.0.0'),
            ('package.json', ['openclaw', 'build', 'openclawVersion'], '^2026.12.1'),
            ('package.json', ['openclaw', 'build', 'openclawVersion'], 'latest'),
            ('package.json', ['openclaw', 'build', 'openclawVersion'], '2026.012.1'),
            ('package.json', ['openclaw', 'build', 'pluginSdkVersion'], '2026.9.4'),
            ('package.json', ['openclaw', 'build', 'pluginSdkVersion'], None),
            ('package.json', ['devDependencies', 'openclaw'], 'latest'),
            ('package-lock.json', ['packages', 'node_modules/openclaw', 'version'], '2026.9.4'),
        ]
        for filename, keys, value in cases:
            with self.subTest(keys=keys, value=value), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / 'source'
                fixture(root)
                receipt_fixture(root)
                document = json.loads((root / filename).read_text())
                target = document
                for key in keys[:-1]:
                    target = target[key]
                target[keys[-1]] = value
                (root / filename).write_text(json.dumps(document))
                output = Path(tmp) / 'output'
                with patch.object(stage, 'ROOT', root), \
                     patch.object(stage.subprocess, 'check_output', return_value=''), \
                     patch.object(stage, '_deny_matcher') as deny:
                    with self.assertRaises(ValueError):
                        stage.stage(output)
                    deny.assert_not_called()
                self.assertFalse(output.exists())

    def test_stage_requires_receipt_bound_to_exact_source_sdk_and_output(self):
        for tamper in ('missing', 'commit', 'sdk', 'sdk-hash', 'source', 'icon', 'lock',
                       'output', 'extra-output', 'receipt-symlink'):
            with self.subTest(tamper=tamper), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / 'source'
                fixture(root)
                receipt_fixture(root)
                path = root / stage.RECEIPT
                receipt = json.loads(path.read_text())
                if tamper == 'missing':
                    path.unlink()
                elif tamper == 'receipt-symlink':
                    copy = root / 'receipt-copy.json'
                    copy.write_bytes(path.read_bytes())
                    path.unlink()
                    path.symlink_to(copy)
                elif tamper in ('commit', 'sdk', 'sdk-hash'):
                    if tamper == 'commit':
                        receipt['sourceCommit'] = '1' * 40
                    elif tamper == 'sdk':
                        receipt['sdk']['version'] = '2026.9.4'
                    else:
                        receipt['sdk']['packageSha256'] = 'not-a-hash'
                    path.write_text(json.dumps(receipt))
                else:
                    changed = {'source': 'src/index.ts', 'lock': 'package-lock.json',
                               'icon': 'assets/icon.png', 'output': 'lib/cli.js', 'extra-output': 'lib/stale.js'}[tamper]
                    with (root / changed).open('a') as stream:
                        stream.write(' ')
                output = Path(tmp) / 'output'
                with patch.object(stage, 'ROOT', root), \
                     patch.object(stage, '_commit', return_value=COMMIT), \
                     patch.object(stage.subprocess, 'check_output', return_value=''), \
                     patch.object(stage, '_deny_matcher') as deny:
                    with self.assertRaises(ValueError):
                        stage.stage(output)
                    deny.assert_not_called()
                self.assertFalse(output.exists())

    def test_build_refuses_wrong_installed_sdk_before_compiler(self):
        for value in ('2026.9.4', '^2026.12.1', None):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / 'source'
                fixture(root)
                metadata = root / 'node_modules/openclaw/package.json'
                host = json.loads(metadata.read_text())
                host['version'] = value
                metadata.write_text(json.dumps(host))
                with patch.object(stage, 'ROOT', root), \
                     patch.object(stage.subprocess, 'run') as compiler, \
                     patch.dict(os.environ, {}, clear=True):
                    with self.assertRaises(ValueError):
                        stage.build()
                    compiler.assert_not_called()

    def test_build_never_executes_compiler_with_deny_key(self):
        with patch.dict(os.environ, {'PLATFORM_DENY_KEY': 'synthetic-not-a-real-key'}), \
             patch.object(stage.subprocess, 'run') as compiler:
            with self.assertRaisesRegex(ValueError, 'Never build'):
                stage.build()
            compiler.assert_not_called()

    def test_failed_build_cannot_reuse_old_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'source'
            fixture(root)
            receipt_fixture(root)
            with patch.object(stage, 'ROOT', root), \
                 patch.object(stage, '_commit', return_value=COMMIT), \
                 patch.object(stage.subprocess, 'run', side_effect=RuntimeError('synthetic failure')), \
                 patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(RuntimeError):
                    stage.build()
            self.assertFalse((root / stage.RECEIPT).exists())

    def test_build_rejects_source_or_sdk_changes_during_compilation(self):
        for changed in ('src/index.ts', 'node_modules/openclaw/package.json',
                        'node_modules/openclaw/dist/plugin-sdk/plugin-entry.d.ts'):
            with self.subTest(changed=changed), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / 'source'
                fixture(root)
                def compile_and_change(*args, **kwargs):
                    compile_fixture()
                    with (root / changed).open('a') as stream:
                        stream.write(' ')
                with patch.object(stage, 'ROOT', root), \
                     patch.object(stage, '_commit', return_value=COMMIT), \
                     patch.object(stage.subprocess, 'run', side_effect=compile_and_change), \
                     patch.dict(os.environ, {}, clear=True):
                    with self.assertRaisesRegex(ValueError, 'changed during compilation'):
                        stage.build()
                self.assertFalse((root / stage.RECEIPT).exists())

    def test_changed_copy_is_not_given_provenance(self):
        guard = stage._leak_guard()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'source'
            fixture(root)
            receipt_fixture(root)
            output = Path(tmp) / 'output'
            copy = stage.shutil.copy2
            def changed_copy(source, dest):
                result = copy(source, dest)
                if source.name == 'package.json':
                    with dest.open('a') as stream:
                        stream.write(' ')
                return result
            with patch.object(stage, 'ROOT', root), \
                 patch.object(stage, '_commit', return_value=COMMIT), \
                 patch.object(stage.subprocess, 'check_output', return_value=''), \
                 patch.object(stage, '_deny_matcher', return_value=DENY), \
                 patch.object(stage, '_leak_guard', return_value=guard), \
                 patch.object(stage.shutil, 'copy2', side_effect=changed_copy):
                with self.assertRaisesRegex(ValueError, 'Payload changed'):
                    stage.stage(output)
            self.assertFalse((output / 'PROVENANCE.json').exists())

    def test_checkout_changes_during_copy_refuse_provenance(self):
        guard = stage._leak_guard()
        for race in ('head', 'dirty-non-build-input'):
            with self.subTest(race=race), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / 'source'
                fixture(root)
                receipt_fixture(root)
                output = Path(tmp) / 'output'
                identity = {'head': COMMIT, 'dirty': ''}
                copy = stage.shutil.copy2
                def changed_copy(source, dest):
                    result = copy(source, dest)
                    if source.name == 'README.md':
                        if race == 'head':
                            identity['head'] = '1' * 40
                        else:
                            (root / 'README.md').write_text('changed generic notes')
                            identity['dirty'] = ' M README.md'
                    return result
                with patch.object(stage, 'ROOT', root), \
                     patch.object(stage, '_commit', side_effect=lambda: identity['head']), \
                     patch.object(stage.subprocess, 'check_output',
                                  side_effect=lambda *a, **k: identity['dirty']), \
                     patch.object(stage, '_deny_matcher', return_value=DENY), \
                     patch.object(stage, '_leak_guard', return_value=guard), \
                     patch.object(stage.shutil, 'copy2', side_effect=changed_copy):
                    with self.assertRaisesRegex(ValueError, 'Source identity or clean-tree'):
                        stage.stage(output)
                self.assertFalse((output / 'PROVENANCE.json').exists())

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
