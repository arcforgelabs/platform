#!/usr/bin/env python3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from managed import candidate


class Discovery(unittest.TestCase):
    def setUp(self):
        self.policy = {'package': '@org/name', 'releases': {'1.9.0': '2026.9.1'}}
        self.package = dict(name='@org/name', latestVersion='1.10.0', family='code-plugin',
                            tags=dict(latest='1.10.0', stable='1.10.0'),
                            compatibility=dict(minGatewayVersion='2026.11.5', pluginApiRange='>=2026.11.5'))
        self.detail = dict(package=self.package, owner=dict(handle='org'))

    def test_compare(self):
        self.assertEqual(candidate(self.policy, self.detail), ('1.10.0', '2026.11.5'))
        self.policy['releases']['1.10.0'] = '2026.11.5'
        self.assertIsNone(candidate(self.policy, self.detail))

    def test_refuse(self):
        for mutation in [dict(name='@other/name'), dict(isDeprecated=True), dict(family='skill'),
                         dict(tags={'stable': '1.10.0', 'latest': '2.0.0'}),
                         dict(latestVersion='2.0.0-beta', tags={'latest': '2.0.0-beta'}),
                         dict(compatibility=dict(minGatewayVersion='2026.11.5', pluginApiRange='*'))]:
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                candidate(self.policy, dict(self.detail, package=dict(self.package, **mutation)))
        with self.assertRaises(ValueError):
            candidate(self.policy, dict(self.detail, owner={'handle': 'other'}))


if __name__ == '__main__':
    unittest.main()
