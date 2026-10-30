#!/usr/bin/env python3
"""Synthetic GitHub transport; real archive extraction, no credentials or provider."""
import importlib.machinery
import importlib.util
import io
import json
from pathlib import Path
import runpy
import tarfile
import tempfile
import types
import unittest
from unittest import mock

FILES = Path(__file__).resolve().parents[1] / 'files'
loader = importlib.machinery.SourceFileLoader('tofu_source', str(FILES / 'platform-tofu-source'))
source = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(source)
ROLE = runpy.run_path(str(FILES / 'platform-role-self'))
SHA = 'a' * 40


def archive(top):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:gz') as tar:
        folder = tarfile.TarInfo(top)
        folder.type = tarfile.DIRTYPE
        tar.addfile(folder)
        marker = tarfile.TarInfo(f'{top}/marker')
        marker.size = len(b'safe-main')
        tar.addfile(marker, io.BytesIO(b'safe-main'))
    buf.seek(0)
    return buf


class SourceTests(unittest.TestCase):
    def test_selected_commit_archive_is_private_and_not_reused(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp) / 'config.json'
            config.write_text(json.dumps({'repo': 'arcforgelabs/platform'}))
            def github(method, path, token):
                self.assertEqual((method, path), ('GET', f'/repos/arcforgelabs/platform/compare/{SHA}...main?per_page=1'))
                return {'status': 'ahead'}
            def tarball(repo, token, sha):
                self.assertEqual(sha, SHA)
                return archive(f'arcforgelabs-platform-{sha}')
            token = types.SimpleNamespace(installation_token=lambda _: 'synthetic', github=github)
            transport = types.SimpleNamespace(tarball=tarball)
            role = {**ROLE, 'load': lambda name, _: token if name == 'github_token' else transport}
            with mock.patch.object(source, 'CONFIG', str(config)), mock.patch.object(source.runpy, 'run_path', return_value=role):
                dest = Path(temp) / 'fresh'
                self.assertEqual(source.fetch(SHA, str(dest)), SHA)
                self.assertEqual((dest / 'marker').read_text(), 'safe-main')
                self.assertEqual(dest.stat().st_mode & 0o777, 0o700)
                with self.assertRaises(FileExistsError):
                    source.fetch(SHA, str(dest))
                # A wrong archive never supplies runnable source.
                transport.tarball = lambda *args: archive('arcforgelabs-platform-' + 'b' * 40)
                with self.assertRaises(ROLE['Refused']):
                    source.fetch(SHA, str(Path(temp) / 'wrong'))
                self.assertFalse((Path(temp) / 'wrong' / 'marker').exists())

    def test_unmerged_commit_stops_before_any_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp) / 'config.json'
            config.write_text(json.dumps({'repo': 'arcforgelabs/platform'}))
            for status in ('behind', 'diverged', None):
                token = types.SimpleNamespace(installation_token=lambda _: 'synthetic', github=lambda *args: {'status': status})
                transport = types.SimpleNamespace(tarball=lambda *args: self.fail('downloaded an unmerged commit'))
                role = {**ROLE, 'load': lambda name, _: token if name == 'github_token' else transport}
                with mock.patch.object(source, 'CONFIG', str(config)), mock.patch.object(source.runpy, 'run_path', return_value=role):
                    with self.assertRaises(ROLE['Refused']):
                        source.fetch(SHA, str(Path(temp) / 'fresh'))
                    self.assertFalse((Path(temp) / 'fresh').exists())


if __name__ == '__main__':
    unittest.main()
