import importlib.util
from pathlib import Path
import tempfile
import unittest
import subprocess
from unittest.mock import patch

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
    def test_tracked_source_requires_clean_reviewed_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            def git(*args):
                subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                                *args], cwd=repo, check=True)
            git('init', '-q')
            root = repo / 'extensions/deputy'
            original = stage.ROOT.parents[1]
            lock = original / 'platform-core.lock'
            files = [name for name in lock.read_text().splitlines() if name.startswith('extensions/deputy/')]
            (repo / lock.name).write_bytes(lock.read_bytes())
            for name in files:
                dest = repo / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes((original / name).read_bytes())
            git('add', '-f', '--', lock.name, *files)
            git('commit', '-qm', 'Reviewed inputs')
            with patch.object(stage, 'ROOT', root):
                stage.require_clean_source()
                extra = root / 'unexpected.txt'
                extra.write_text('fixture')
                with self.assertRaises(ValueError):
                    stage.require_clean_source()
                extra.unlink()
                target = root / 'src/cli.ts'
                target.unlink()
                with self.assertRaises(ValueError):
                    stage.require_clean_source()
                target.write_text('changed')
                git('commit', '-qam', 'Unreviewed edit')
                with self.assertRaisesRegex(ValueError, 'manifest'):
                    stage.require_clean_source()

    def test_private_profiles_and_customer_defaults_are_rejected(self):
        for name, content in [
            ('ACCOUNT.md', 'private mapping'),
            ('README.md', 'https://field.' + 'globexearthmovers.test'),
            ('NOTES.md', 'acme dental payroll'),
            ('NOTES.md', 'Acme-Dental worker'),
        ]:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / name).write_text(content)
                with self.assertRaises(ValueError): stage.validate(root, DENY)

    def test_blank_template_is_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'ACCOUNT.template.md').write_text('# Account\n\nInstall host:\n')
            stage.validate(root, DENY)

    def test_no_deny_key_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'README.md').write_text('fine')
            with self.assertRaises(ValueError): stage.validate(root)

    def test_symlinks_cannot_smuggle_private_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'link').symlink_to('/etc/passwd')
            with self.assertRaises(ValueError): stage.validate(root, DENY)

if __name__ == '__main__': unittest.main()
