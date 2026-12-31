import unittest

from desktop_match import matches


class DesktopMatchTests(unittest.TestCase):
    def setUp(self):
        self.root = "components/openclaw-linux-desktop/"
        self.local = {self.root + name: ("100644", "b" * 40) for name in (
            ".gitattributes", "release.json", "openclaw.desktop",
            "desktop-cli-version.patch", "desktop-link-registration.patch",
            "gateway-switch-fixture.patch", "resize-background.patch",
            "webkit-input-admission.patch", "webkit.patch",
        )}
        self.local[self.root + "build.sh"] = ("100644", "dea9d39e344b8bc2cd301513b62b80972e36dd12")
        self.workflow = ".github/workflows/openclaw-linux-desktop.yml"
        self.public = {**self.local, self.workflow: ("100644", "2e98049e7f6b9679cbf75710c37351fe19e03c09")}

    def test_directories_and_documentation_can_differ(self):
        self.local[self.root[:-1]] = ("040000", "c" * 40)
        self.public[self.root[:-1]] = ("040000", "d" * 40)
        self.local[self.root + "README.md"] = ("100644", "e" * 40)
        self.public[self.root + "README.md"] = ("100644", "f" * 40)
        self.assertTrue(matches(self.local, self.public))

    def test_private_input_change(self):
        self.local[self.root + "release.json"] = ("100644", "c" * 40)
        self.assertFalse(matches(self.local, self.public))

    def test_unreviewed_workflow(self):
        self.public[self.workflow] = ("100644", "d" * 40)
        self.assertFalse(matches(self.local, self.public))

    def test_missing_or_extra_or_non_regular_inputs_on_both_sides(self):
        for path, entry in [
            (self.root + "webkit.patch", None),
            (self.root + "new.patch", ("100644", "e" * 40)),
            (self.root + "openclaw.desktop", ("120000", "b" * 40)),
            (self.root + "build.sh", ("100644", "c" * 40)),
            ("components/.gitattributes", ("100644", "f" * 40)),
        ]:
            with self.subTest(path=path):
                local, public = self.local.copy(), self.public.copy()
                for tree in [local, public]:
                    if entry is None:
                        del tree[path]
                    else:
                        tree[path] = entry
                self.assertFalse(matches(local, public))


if __name__ == "__main__":
    unittest.main()
