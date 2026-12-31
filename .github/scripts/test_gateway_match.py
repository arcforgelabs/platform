"""The private gateway checks are the fallback for every unreviewed change."""
import unittest

from gateway_match import PRIVATE, PUBLIC, ROLE, matches


class GatewayMatchTests(unittest.TestCase):
    def test_reviewed_projection_and_private_inputs(self):
        self.assertTrue(matches(PRIVATE, PUBLIC))
        for path in ("versions.yaml", "scripts/install-ansible", ROLE + "defaults",
                     ROLE + "filter_plugins", ROLE + "tasks/recommended-setup.yml",
                     ROLE + "tests/test-recommended-setup.sh", ROLE + "tests/test-plugin-drift.py",
                     ROLE + "files/managed-plugins.json", ROLE + "files/merge-secrets.py"):
            with self.subTest(path=path):
                self.assertIn(path, PRIVATE)
                self.assertFalse(matches({**PRIVATE, path: ("100644", "a" * 40)}, PUBLIC))
        self.assertFalse(matches({**PRIVATE, "ansible.cfg": ("100644", "b" * 40)}, PUBLIC))
        self.assertFalse(matches({**PRIVATE, ROLE + "library": ("040000", "c" * 40)}, PUBLIC))

    def test_public_source_and_modes(self):
        path = "components/gateway-setup"
        self.assertFalse(matches(PRIVATE, {}))
        self.assertFalse(matches(PRIVATE, {path: ("040000", "d" * 40)}))
        self.assertFalse(matches(PRIVATE, {path: ("120000", PUBLIC[path][1])}))


if __name__ == "__main__":
    unittest.main()
