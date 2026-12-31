"""Check distribution rules using made-up names only."""
from pathlib import Path
import json
import runpy
import unittest

here = Path(__file__).resolve().parent
rules = runpy.run_path(str(here / "import-manifest"))
forms = runpy.run_path(str(here.parent / "customers/forms.py"))


class Distribution(unittest.TestCase):
    def test_operational_inputs_stay_out_even_with_a_broad_include(self):
        for path in ("docs/handover/week/notes.md", "docs/team/HANDOVER.md",
                     "security/handovers/log.md", "ansible/inventory/hosts.yml",
                     "hosts/example/setup", "workstations/example/readme",
                     "testboxes/example/box.yml", "ui/e2e/fixtures/sample.ts",
                     "tofu/demo/tests/fixtures/order.json", "test/data.fixture.json"):
            with self.subTest(path=path):
                broad = {"include": [{"path": path.split("/")[0] + "/"}]}
                self.assertFalse(rules["exported"](broad, path))

    def test_reports_only_a_count_for_identifying_files(self):
        base = runpy.run_path(str(here / "test-import-manifest.py"))["base"]
        result = base(**{"docs/c0test.md": "test", "docs/other.bin": "a\x00C0TEST"}).build()
        self.assertFalse(result["ok"])
        self.assertIn("account or box IDs: 2", " ".join(result["blockers"]))
        self.assertNotIn("c0test", json.dumps(result).lower())

    def test_box_references_stay_private(self):
        base = runpy.run_path(str(here / "test-import-manifest.py"))["base"]
        result = base(**{
            "customers/c0test.yaml": "id: c0test\nboxes:\n  b12345:\n    agent_name: Demo\n",
            "docs/sample.md": "B12345",
        }).build()
        self.assertFalse(result["ok"])
        self.assertIn("account or box IDs: 1", " ".join(result["blockers"]))
        self.assertNotIn("b12345", json.dumps(result).lower())

    def test_examples_stay_out_of_live_inputs(self):
        m = rules["load"]()
        for name in ("import-manifest.toml", "README.md", "import-manifest"):
            self.assertFalse(rules["exported"](m, "scripts/public-repo/" + name))
        for name in ("customer.yaml", "hosts.yml", "README.md"):
            self.assertTrue(rules["exported"](m, "scripts/public-repo/examples/" + name))
        self.assertEqual(1, forms["check"]((here / "examples/customer.yaml").read_text()))
        self.assertTrue(rules["refused"]("customers/c0fake.yaml"))
        self.assertTrue(rules["exported"](m, "scripts/customers/verify-handoff"))


if __name__ == "__main__":
    unittest.main()
