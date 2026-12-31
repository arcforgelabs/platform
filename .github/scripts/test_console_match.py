"""Exercise Console proof selection with synthetic assembled trees."""
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

matcher = runpy.run_path(str(Path(__file__).with_name("console_match.py")))
BLOB = ("100644", "a" * 40)
EDIT = ("100644", "b" * 40)
IMAGE = "ansible/roles/keycloak/defaults/main.yml"


class ConsoleMatchTest(unittest.TestCase):
    def setUp(self):
        self.owned = matcher["REQUIRED"] | {"ui/src/test.tsx"}
        self.public = dict.fromkeys(self.owned, BLOB)
        self.private = self.public.copy()
        self.private[IMAGE] = BLOB
        self.private["ui/worker/keycloak.ts"] = BLOB
        self.public["ui/worker/keycloak.ts"] = EDIT
        pins = {k: matcher["fingerprint"](self.private, self.public, self.owned, k)
                for k in ("console-browser", "console-signin")}
        override = patch.dict(matcher["PINS"], pins)
        override.start()
        self.addCleanup(override.stop)

    def covered(self):
        return matcher["matches"](self.private, self.public, self.owned)

    def test_shared_change_requires_same_source_and_mode(self):
        self.assertEqual(self.covered(), ["console-browser", "console-signin"])
        for path in self.owned:
            with patch.dict(self.private, {path: EDIT}):
                self.assertEqual(self.covered(), [])
                with patch.dict(self.public, {path: EDIT}):
                    self.assertEqual(self.covered(), ["console-browser", "console-signin"])
            link = {path: ("120000", BLOB[1])}
            with patch.dict(self.private, link), patch.dict(self.public, link):
                self.assertEqual(self.covered(), [])
        self.owned.remove("ui/pnpm-lock.yaml")
        self.assertEqual(self.covered(), [])

    def test_reviewed_exceptions_are_exact(self):
        for tree in (self.private, self.public):
            for path in ("ui/e2e/new.spec.ts", "ui/src/routeTree.gen.ts", "ui/theme/src/kc.gen.tsx", ".npmrc"):
                with patch.dict(tree, {path: EDIT}):
                    self.assertEqual(self.covered(), [])
            with patch.dict(tree):
                del tree["ui/worker/keycloak.ts"]
                self.assertEqual(self.covered(), [])
        self.private[IMAGE] = EDIT
        self.assertEqual(self.covered(), ["console-browser"])
