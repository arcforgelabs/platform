import importlib.util
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest

spec = importlib.util.spec_from_file_location('explainer_build', Path(__file__).parents[1] / 'scripts/build.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
ROOT = '<section id="test-explanation" data-explainer-root><h2>Readable without scripts</h2></section>'

class BuildTests(unittest.TestCase):
    def test_no_engine_required(self):
        fragment, document, manifest = build.package(ROOT, 'A < B')
        self.assertEqual(fragment, ROOT)
        self.assertIn('<title>A &lt; B</title>', document)
        self.assertFalse(manifest['theme_engine'])
        self.assertEqual(manifest['inline_scripts_checked'], 0)

    def test_engine_embedded_and_checked(self):
        fragment, document, manifest = build.package(build.STYLE + ROOT + build.SCRIPT, 'Theme')
        self.assertTrue(manifest['theme_engine'])
        self.assertNotIn('explainer:theme-style', fragment)
        self.assertNotIn('explainer:theme-script', fragment)
        self.assertEqual(manifest['inline_scripts_checked'], 1)
        self.assertLess(manifest['document_bytes'], 20000)

    def test_reject_remote_resource(self):
        for element in ['<img src="https://example.com/x.png">', '<script src="local.js"></script>', '<link rel="stylesheet" href="local.css">', '<style>@import "remote.css";</style>', '<style>p{background:url(https://example.com/x.png)}</style>', '<iframe src="local.html"></iframe>']:
            with self.subTest(element=element), self.assertRaises(ValueError):
                build.package(ROOT + element, 'No external resources')

    def test_reject_broken_scripts(self):
        with self.assertRaisesRegex(ValueError, 'syntax'):
            build.package(ROOT + '<script>const broken = ;</script>', 'Broken')

    def test_reject_shell_duplicate_root_and_inert_events(self):
        for text in ['<html>' + ROOT + '</html>', ROOT + ROOT, ROOT.replace('id="test-explanation"', ''), ROOT + '<button onclick="alert(1)">Click</button>', ROOT + '<a href="javascript:alert(1)">Bad</a>']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                build.package(text, 'Invalid')

    def test_engine_markers_are_paired(self):
        with self.assertRaisesRegex(ValueError, 'marker'):
            build.package(ROOT + build.STYLE, 'Half an engine')

    def test_links_and_embedded_images_remain(self):
        source = ROOT + '<a href="https://example.com/source">Source</a><img alt="Small image" src="data:image/png;base64,AA==">'
        self.assertEqual(build.package(source, 'Portable')[0], source)

    def test_cli_preserves_prior_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            source = directory / 'source.html'
            source.write_text(ROOT)
            prefix = directory / 'result'
            command = [sys.executable, str(Path(__file__).parents[1] / 'scripts/build.py'), str(source), '--out', str(prefix)]
            first = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            output = directory / 'result.html'
            initial = output.read_bytes()
            source.write_text(ROOT.replace('Readable', 'Changed'))
            second = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(second.returncode, 1)
            self.assertIn('Output exists', second.stderr)
            self.assertEqual(output.read_bytes(), initial)

if __name__ == '__main__':
    unittest.main()
