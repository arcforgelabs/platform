#!/usr/bin/env python3
"""Tests of scripts/public-repo/import-manifest over a small made-up git repo.

    python3 -I scripts/public-repo/test-import-manifest.py
"""
import importlib.machinery
import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader("import_manifest", str(HERE / "import-manifest"))
im = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(im)

PIN = "a" * 40
GOOD_CI = f"""on: pull_request
jobs:
  a:
    runs-on: ubuntu-latest
    steps:
    - uses: actions/checkout@{PIN}
    - uses: ./.github/actions/local
"""
CODEOWNERS = "/.github/CODEOWNERS @arcforgelabs/arcforgelabs-secops\n/tofu/github/ @arcforgelabs/arcforgelabs-secops\n"
MANIFEST = {
    "form": 1,
    "include": [{"path": ".github/", "why": "w"}, {"path": "tofu/", "why": "w"},
                {"path": "docs/", "why": "w"}, {"path": "customers/README.md", "why": "w"}],
    "exclude": [{"path": "docs/private.md", "why": "w"}, {"path": "tofu/web/bundle/", "why": "w"}],
    "bundle": [{"path": "tofu/web/bundle/", "keep": False, "build": "scripts/build-web"}],
    "codeowners": {"team": "@arcforgelabs/arcforgelabs-secops", "gate_paths": ["/.github/CODEOWNERS", "/tofu/github/"]},
}


class Repo:
    def __init__(self, files: dict[str, str]):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)
        run = lambda *a: subprocess.run(("git", "-C", str(self.path), *a), check=True, capture_output=True)
        run("init", "-q")
        for name, text in files.items():
            (self.path / name).parent.mkdir(parents=True, exist_ok=True)
            (self.path / name).write_text(text)
        run("add", "-A")
        run("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "t")

    def build(self, manifest=MANIFEST):
        try:
            return im.build(self.path, "HEAD", manifest)
        finally:
            self.tmp.cleanup()


def base(**extra):
    files = {
        ".github/workflows/ci.yml": GOOD_CI,
        ".github/CODEOWNERS": CODEOWNERS,
        "tofu/github/main.tf": "# t\n",
        "tofu/web/bundle/index.js": "x\n",
        "docs/design.md": "Read docs/private.md first.\n",
        "docs/private.md": "live state\n",
        "customers/README.md": "form\n",
        "customers/c0test.yaml": "name: made-up\n",
        "secrets/x.sops.yaml": "enc\n",
        "loose.txt": "no rule names me\n",
    }
    files.update(extra)
    return Repo(files)


class Build(unittest.TestCase):
    def test_no_export_without_reference_inventory(self):
        with self.assertRaisesRegex(im.ManifestError, "No customer inventory"):
            Repo({"customers/README.md": "guide"}).build()

    def test_clean_tree_is_ok_and_allow_list_fails_closed(self):
        r = base().build()
        self.assertTrue(r["ok"], r["blockers"])
        paths = {f["path"] for f in r["files"]}
        self.assertIn("customers/README.md", paths)
        for private in ("loose.txt", "customers/c0test.yaml", "secrets/x.sops.yaml",
                        "docs/private.md", "tofu/web/bundle/index.js"):
            self.assertNotIn(private, paths)
        self.assertEqual(r["warnings"][0]["private_path"], "docs/private.md")

    def test_digest_is_stable_and_follows_content(self):
        a, b = base().build(), base().build()
        self.assertEqual(a["export_digest"], b["export_digest"])
        c = base(**{"docs/design.md": "changed\n"}).build()
        self.assertNotEqual(a["export_digest"], c["export_digest"])

    def test_refused_file_blocks_even_when_included(self):
        m = {**MANIFEST, "include": MANIFEST["include"] + [{"path": "customers/", "why": "w"}]}
        r = base().build(m)
        self.assertFalse(r["ok"])
        self.assertIn("Files refused by distribution policy: 1", r["blockers"])
        self.assertNotIn("c0test", str(r))
        self.assertEqual(10, r["private_files"] + r["exported_files"])

    def test_platform_export_keeps_staff_settings_private_in_every_stack(self):
        private = ("tofu/example/staff.auto.tfvars", "tofu/example/nested/service-staff.auto.tfvars",
                   "tofu/example/staff.auto.tfvars.json")
        files = {name: "# sample" for name in (*private, "tofu/example/main.tf")}
        result = base(**files).build(im.load())
        exported = {row["path"] for row in result["files"]}
        self.assertIn("tofu/example/main.tf", exported)
        self.assertFalse(exported.intersection(private))

    def test_self_hosted_and_expression_runners_block(self):
        for runs_on in ("[self-hosted, arcforge-ci]", "${{ inputs.box && 'self-hosted' || 'ubuntu-latest' }}",
                        "${{ matrix.os }}", "my-runner", ""):
            text = GOOD_CI.replace("runs-on: ubuntu-latest", f"runs-on: {runs_on}")
            r = base(**{".github/workflows/ci.yml": text}).build()
            self.assertFalse(r["ok"], runs_on)

    def test_hosted_labels_pass(self):
        for label in ("ubuntu-24.04", "ubuntu-slim", "windows-latest", "'ubuntu-latest'"):
            text = GOOD_CI.replace("runs-on: ubuntu-latest", f"runs-on: {label}")
            self.assertTrue(base(**{".github/workflows/ci.yml": text}).build()["ok"], label)

    def test_outside_and_unpinned_actions_block(self):
        for use in (f"openclaw/clawhub/.github/workflows/p.yml@{PIN}", "actions/checkout@v4",
                    f"someone/action@{PIN}", "docker://alpine"):
            text = GOOD_CI.replace(f"actions/checkout@{PIN}", use)
            r = base(**{".github/workflows/ci.yml": text}).build()
            self.assertFalse(r["ok"], use)

    def test_action_files_are_checked_too(self):
        action = "runs:\n  using: composite\n  steps:\n  - uses: someone/x@" + PIN + "\n"
        r = base(**{".github/actions/local/action.yml": action}).build()
        self.assertFalse(r["ok"])

    def test_codeowners_catch_all_and_wrong_owner_block(self):
        r = base(**{".github/CODEOWNERS": "* @someone\n" + CODEOWNERS}).build()
        self.assertTrue(any("catch-all" in b for b in r["blockers"]))
        r = base(**{".github/CODEOWNERS": "/.github/CODEOWNERS @arcforgelabs/arcforgelabs-secops\n"
                                          "/tofu/github/ @arcforgelabs/arcforgelabs-secops @someone\n"}).build()
        self.assertTrue(any("/tofu/github/ must be owned" in b for b in r["blockers"]))


class Check(unittest.TestCase):
    paths = ["tofu/web/bundle/index.js", "tofu/github/main.tf", "docs/private.md", ".github/CODEOWNERS",
             "customers/README.md"]

    def test_manifest_fits(self):
        self.assertEqual(im.check(MANIFEST, self.paths), [])

    def test_undeclared_bundle(self):
        self.assertIn("bundle tofu/api/bundle/ has no [[bundle]] entry",
                      im.check(MANIFEST, self.paths + ["tofu/api/bundle/x.js"]))

    def test_dropped_bundle_needs_build(self):
        m = {**MANIFEST, "bundle": [{"path": "tofu/web/bundle/", "keep": False}]}
        self.assertTrue(any("needs build" in p for p in im.check(m, self.paths)))

    def test_keep_false_must_be_excluded(self):
        m = {**MANIFEST, "exclude": [MANIFEST["exclude"][0]]}
        self.assertTrue(any("keep = false but is exported" in p for p in im.check(m, self.paths)))

    def test_stale_rules(self):
        m = {**MANIFEST, "include": MANIFEST["include"] + [{"path": "gone/", "why": "w"}],
             "exclude": MANIFEST["exclude"] + [{"path": "elsewhere/x", "why": "w"}]}
        problems = im.check(m, self.paths)
        self.assertIn("include gone/ names no file", problems)
        self.assertIn("exclude elsewhere/x is not inside an include", problems)

    def test_real_manifest_loads(self):
        m = im.load()
        self.assertTrue(m["include"] and m["codeowners"]["gate_paths"])
        self.assertTrue(all(b.get("build") for b in m["bundle"]))


if __name__ == "__main__":
    unittest.main()
