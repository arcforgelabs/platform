"""A passing package build cannot replace the end-to-end vault test."""
import unittest

from vault_match import E2E, PRIVATE, PUBLIC, matches


class VaultMatchTest(unittest.TestCase):
    def test_requires_checked_package_shared_test_and_vault_job(self):
        inputs = [{E2E + "run.mjs"}, ["bitwarden"], {"Autofill with a local test vault"}]
        self.assertTrue(matches(PRIVATE, PUBLIC, *inputs))
        for i in range(len(inputs)):
            with self.subTest(missing=i):
                self.assertFalse(matches(PRIVATE, PUBLIC, *inputs[:i], set(), *inputs[i+1:]))

    def test_install_and_test_drift_require_private_flow(self):
        for side, tree in enumerate((PRIVATE, PUBLIC)):
            for path, (mode, blob) in tree.items():
                for changed in [(mode, "0" * 40), ("120000", blob), None]:
                    with self.subTest(path=path, changed=changed):
                        trees = [PRIVATE, PUBLIC]
                        trees[side] = {**tree, path: changed}
                        self.assertFalse(matches(*trees, {E2E + "run.mjs"}, ["bitwarden"],
                                                 {"Autofill with a local test vault"}))


if __name__ == "__main__":
    unittest.main()
