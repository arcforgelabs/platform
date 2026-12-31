import unittest

from connector_match import connector_matches


class ConnectorMatchTests(unittest.TestCase):
    def setUp(self):
        role = "ansible/roles/gateway-runner/"
        files = {
            "scripts/install-ansible": ("100755", "ada8734002cdc35d7e93386187f84abc7c55c996"),
            role + "tasks/cloudflared.yml": ("100644", "b49e99f41afeb431b530f32d8a44a609b8b34d69"),
            role + "tests/cloudflared-package-test.sh": ("100644", "a5b45946631c07e240156e3bbd0fc481f93faf0a"),
            role + "tests/cloudflared-package-test.py": ("100644", "03ea87b6c4682dfbef010dec4eda66e6e3c3e028"),
        }
        self.prefix = "components/connector-package/"
        self.private = dict(files)
        self.public = {self.prefix + path: ("100644", entry[1]) for path, entry in files.items()}
        self.private["versions.yaml"] = ("100644", "d673493f255a301406a878bd2e2b31ddf4e21c25")
        self.public[self.prefix + "versions.yaml"] = ("100644", "5ec798e38a741efcf7b4a9dcb5a8afb7a848735e")
        self.public[".github/workflows/connector-package.yml"] = (
            "100644", "7ff19506e73ea8fafa350b535cb4f07cdba826d6")

    def test_reviewed_inputs(self):
        self.assertTrue(connector_matches(self.private, self.public))

    def test_each_required_input_falls_back_on_missing_mode_or_content_drift(self):
        for tree in (self.private, self.public):
            for path, (mode, sha) in list(tree.items()):
                with self.subTest(path=path):
                    del tree[path]
                    self.assertFalse(connector_matches(self.private, self.public))
                    tree[path] = ("120000", sha)
                    self.assertFalse(connector_matches(self.private, self.public))
                    tree[path] = (mode, "f" * 40)
                    self.assertFalse(connector_matches(self.private, self.public))
                    tree[path] = (mode, sha)

    def test_matching_edits_require_review_of_new_dependencies(self):
        path = "ansible/roles/gateway-runner/tests/cloudflared-package-test.py"
        self.private[path] = self.public[self.prefix + path] = ("100644", "f" * 40)
        self.assertFalse(connector_matches(self.private, self.public))


if __name__ == "__main__":
    unittest.main()
