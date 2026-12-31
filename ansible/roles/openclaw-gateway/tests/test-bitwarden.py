#!/usr/bin/env python3
"""Check the private installation tasks. Core checks the rendered profile."""
import json
from pathlib import Path
import unittest
import yaml

ROLE = Path(__file__).resolve().parents[1]


class Bitwarden(unittest.TestCase):
    def test_source_is_the_reviewed_package(self):
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        source = Path(defaults['openclaw_gateway_bitwarden_source'].replace('{{ role_path }}', str(ROLE))).resolve()
        package = json.loads((source / 'package.json').read_text())
        self.assertEqual(package['name'], '@arcforgelabs/openclaw-bitwarden-autofill')
        for name in defaults['openclaw_gateway_bitwarden_files']:
            self.assertTrue((source / name).exists(), name)
        tasks = (ROLE / 'tasks/bitwarden.yml').read_text()
        self.assertIn("'arcforgelabs-openclaw-bitwarden-autofill-' ~ openclaw_gateway_bitwarden_version ~ '.tgz'", tasks)


if __name__ == '__main__':
    unittest.main()
