import unittest
from dataclasses import replace
from test_private_review import Review as Fixture
import staff_scope as s

class Staff(unittest.TestCase):
    def setUp(self):
        f = Fixture()
        f.setUp()
        self.order = f.order
        self.args = (self.order, "e"*64, "f"*64, 10, 310)
        self.subject = "12345678-1234-4123-8123-123456789abc"
        self.auth = dict(metadata=dict(s.EXPECTED, private_subject=self.subject,
                         configured_holder=self.subject), policies=["console-2059-auth"],
                         token_policies=["console-2059-auth"])
        self.claims = dict(sub=self.subject, console_2059_holder=self.subject,
                           iss=s.ISSUER, azp=s.CLIENT, aud=[s.CLIENT], auth_time=11, iat=12, exp=312,
                           **{"console_2059_"+k:v for k,v in s.EXPECTED.items()})

    def check(self, now=13, args=None, **updates):
        return s.check(*(args or self.args), s.binding(*self.args), self.subject,
                       dict(self.claims, **updates), self.auth, now)

    def test_exact(self):
        self.assertEqual(self.check(), 310)

    def test_wrong_identity_or_cut(self):
        for change in [dict(sub="another"), dict(console_2059_run="53059486835"),
                       dict(aud=[s.CLIENT, "other"]), dict(auth_time=10), dict(now=310),
                       dict(console_2059_confirmation="a"*64)]:
            with self.assertRaises(ValueError):
                self.check(**change)

    def test_changed_order(self):
        with self.assertRaises(ValueError):
            self.check(args=(replace(self.order, plan="f"*64), *self.args[1:]))
        self.auth["identity_policies"] = ["other"]
        with self.assertRaises(ValueError):
            self.check()


    def test_subject_pinned_separately(self):
        role = s.role_for_review(self.subject)
        self.assertEqual(role["bound_subject"], self.subject)
        self.assertEqual(role["bound_claims"]["console_2059_holder"], self.subject)
        self.assertEqual(role["bound_claims"]["console_2059_run"], "53078342034")
        with self.assertRaises(ValueError):
            s.role_for_review("UNRESOLVED-DO-NOT-INSTALL")
        with self.assertRaises(ValueError):
            s.role_for_review("00000000-0000-0000-0000-000000000000")
