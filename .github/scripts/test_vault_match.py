"""A passing package build cannot replace the end-to-end vault test."""
import unittest
from unittest.mock import patch

from vault_match import DEFAULTS, E2E, PRIVATE, PUBLIC, matches


REVIEWED = b'''openclaw_gateway_version: 2026.12.17
openclaw_gateway_bitwarden: "{{ (openclaw_gateway_customer | default({})).bitwarden | default(false) | bool }}"
openclaw_gateway_bitwarden_source: "{{ role_path }}/../../../extensions/bitwarden"
openclaw_gateway_bitwarden_files: [package.json, package-lock.json, tsconfig.json, openclaw.plugin.json, README.md, LICENSE, src, skills]
openclaw_gateway_bitwarden_cli_version: "2026.11.1"
openclaw_gateway_bitwarden_cli_prefix: "{{ openclaw_gateway_home }}/.arcforge/bitwarden-cli"
'''
BLOB = ("100644", "a" * 40)
LOCAL = {**PRIVATE, DEFAULTS: BLOB}


class VaultMatchTest(unittest.TestCase):
    def setUp(self):
        reader = patch("subprocess.check_output", return_value=REVIEWED)
        self.blob = reader.start()
        self.addCleanup(reader.stop)

    def test_only_reviewed_role_inputs_allow_reuse(self):
        def covered(tree=LOCAL):
            return matches(tree, PUBLIC, {E2E + "run.mjs"}, ["bitwarden"], {"Autofill with a local test vault"})

        self.blob.return_value = b"openclaw_gateway_hubspot_version: 9.9.9\n" + REVIEWED
        self.assertTrue(covered())
        self.blob.assert_called_once_with(["git", "cat-file", "blob", BLOB[1]], timeout=5)
        for line in REVIEWED.splitlines():
            for data in (REVIEWED.replace(line, b""), REVIEWED.replace(line, line + b"x"),
                         REVIEWED + line + b"\n"):
                self.blob.return_value = data
                self.assertFalse(covered())
        self.blob.return_value = REVIEWED
        self.assertFalse(covered(PRIVATE))
        self.assertFalse(covered({**PRIVATE, DEFAULTS: ("120000", BLOB[1])}))
        self.blob.side_effect = OSError()
        self.assertFalse(covered())

    def test_requires_checked_package_shared_test_and_vault_job(self):
        inputs = [{E2E + "run.mjs"}, ["bitwarden"], {"Autofill with a local test vault"}]
        self.assertTrue(matches(LOCAL, PUBLIC, *inputs))
        for i in range(len(inputs)):
            with self.subTest(missing=i):
                self.assertFalse(matches(LOCAL, PUBLIC, *inputs[:i], set(), *inputs[i+1:]))

    def test_install_and_test_drift_require_private_flow(self):
        for side, tree in enumerate((PRIVATE, PUBLIC)):
            for path, (mode, blob) in tree.items():
                for changed in [(mode, "0" * 40), ("120000", blob), None]:
                    with self.subTest(path=path, changed=changed):
                        trees = [LOCAL, PUBLIC]
                        trees[side] = {**trees[side], path: changed}
                        self.assertFalse(matches(*trees, {E2E + "run.mjs"}, ["bitwarden"],
                                                 {"Autofill with a local test vault"}))


if __name__ == "__main__":
    unittest.main()
