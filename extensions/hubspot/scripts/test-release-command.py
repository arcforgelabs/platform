import argparse
import importlib.machinery
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

source = Path(__file__).resolve().parents[3] / 'cli/forge-tools'
loader = importlib.machinery.SourceFileLoader('forge_cli', str(source))
spec = importlib.util.spec_from_loader(loader.name, loader)
cli = importlib.util.module_from_spec(spec)
loader.exec_module(cli)

class ReleaseCommandTests(unittest.TestCase):
    def test_failure_never_stages(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = argparse.Namespace(name='hubspot', target='clawhub', out=tmp+'/new', dry_run=False)
            with patch.object(cli.subprocess, 'run') as run:
                run.return_value.returncode = 7
                self.assertEqual(cli.command_plugin_stage(args), 7)
                self.assertEqual(run.call_count, 1)
                self.assertFalse(Path(args.out).exists())

    def test_dry_run_never_executes_or_creates_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = argparse.Namespace(name='hubspot', target='openclaw', out=tmp+'/new', dry_run=True)
            with patch.object(cli.subprocess, 'run') as run:
                self.assertEqual(cli.command_plugin_stage(args), 0)
                run.assert_not_called()
                self.assertFalse(Path(args.out).exists())

if __name__ == '__main__': unittest.main()
