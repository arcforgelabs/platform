#!/usr/bin/env python3
"""Offline tests for denylist.py. Made-up names and a fixed test key only."""
import importlib.util
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

spec = importlib.util.spec_from_file_location("denylist", Path(__file__).with_name("denylist.py"))
denylist = importlib.util.module_from_spec(spec)
spec.loader.exec_module(denylist)

KEY = "00" * 16 + "11" * 16
ENV = {"PLATFORM_DENY_KEY": KEY}
TERMS = "# made-up test terms\nAcme Dental\nGlobex Earthmovers\nzorbo\n"
CUSTOMER = "id: c7k2mq\ndisplay_name: Initech Pty Ltd\nstaff:\n  emails: [jo@initech-labs.test, ops@arcforge.au]\n"


class Fixture:
    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "terms.txt").write_text(TERMS)
        (root / "customers").mkdir()
        (root / "customers" / "c7k2mq.yaml").write_text(CUSTOMER)
        self.list = root / "deny-hashes.txt"
        terms = denylist.read_terms(root / "terms.txt") + denylist.customer_terms(root / "customers")
        self.list.write_text(denylist.build(bytes.fromhex(KEY), terms))
        self.root = root
        return self

    def __exit__(self, *exc):
        self.tmp.cleanup()

    def matcher(self):
        return denylist.Matcher.ready(self.list, ENV)


class DenyListTests(unittest.TestCase):
    def test_list_holds_no_plain_name(self):
        with Fixture() as fx:
            text = fx.list.read_text().lower()
            for word in ("acme", "globex", "zorbo", "initech", "jo@"):
                self.assertNotIn(word, text)

    def test_every_spelling_of_a_term_matches(self):
        with Fixture() as fx:
            m = fx.matcher()
            for text in ("Acme Dental", "acme-dental", "ACMEDENTAL.example", "see acme_dental now",
                         "https://globex-earthmovers.test", "Initech Pty Ltd", "initech-labs", "jo@initech-labs.test",
                         "zorbo"):
                self.assertTrue(m.hit(text), text)

    def test_other_text_passes(self):
        with Fixture() as fx:
            m = fx.matcher()
            for text in ("Acme", "initech", "dental lab", "zorbonaut", "ops@arcforge.au", "arcforge"):
                self.assertFalse(m.hit(text), text)

    def test_wrong_key_refuses(self):
        # A wrong key would match nothing; the key-check line stops that.
        with Fixture() as fx:
            with self.assertRaises(denylist.NotReady):
                denylist.Matcher.ready(fx.list, {"PLATFORM_DENY_KEY": "22" * 32})

    def test_list_without_key_check_refuses(self):
        with Fixture() as fx:
            lines = [l for l in fx.list.read_text().splitlines() if not l.startswith("key-check ")]
            fx.list.write_text("\n".join(lines) + "\n")
            with self.assertRaises(denylist.NotReady):
                denylist.Matcher.ready(fx.list, ENV)

    def test_fails_closed(self):
        with Fixture() as fx:
            for env in ({}, {"PLATFORM_DENY_KEY": "zz"}, {"PLATFORM_DENY_KEY": "00" * 8}):
                with self.assertRaises(denylist.NotReady):
                    denylist.Matcher.ready(fx.list, env)
            empty = fx.root / "empty.txt"
            empty.write_text("# nothing yet\n")
            with self.assertRaises(denylist.NotReady):
                denylist.Matcher.ready(empty, ENV)
            with self.assertRaises(denylist.NotReady):
                denylist.Matcher.ready(fx.root / "missing.txt", ENV)

    def test_shipped_list_refuses_until_built(self):
        # The committed list is empty until the key holder builds it.
        try:
            denylist.Matcher.ready(denylist.LIST, ENV)
        except denylist.NotReady:
            return
        self.assertTrue(denylist.load_list())

    def test_check_prints_place_never_term(self):
        with Fixture() as fx:
            doc = fx.root / "doc.md"
            doc.write_text("fine\nwe met Acme Dental\n")
            out, err = io.StringIO(), io.StringIO()
            import os
            old = os.environ.get("PLATFORM_DENY_KEY")
            os.environ["PLATFORM_DENY_KEY"] = KEY
            try:
                with redirect_stdout(out), redirect_stderr(err):
                    code = denylist.main(["check", "--list", str(fx.list), str(doc)])
            finally:
                if old is None:
                    os.environ.pop("PLATFORM_DENY_KEY")
                else:
                    os.environ["PLATFORM_DENY_KEY"] = old
            self.assertEqual(code, 1)
            self.assertIn("doc.md:2:", out.getvalue())
            self.assertNotIn("acme", out.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
