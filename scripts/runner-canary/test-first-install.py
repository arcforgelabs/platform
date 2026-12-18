import unittest
from contextlib import nullcontext
from unittest.mock import patch

import first_install as installer
import writer_release as release


class Fixture:
    def __init__(self):
        self.state = {}
        self.reserved = False
        self.identities = ("installer", "reader")

    def exclusive(self, target, grant):
        assert (target, grant) == ("prod-forge-openbao", release.PILOT)
        return nullcontext()

    def verified_entities(self):
        return self.identities

    def capabilities(self, who, path):
        return {"update"} if who == "installer" else {"read"}

    def read_policy(self, who, path):
        assert who == "reader"
        return self.state.get(path)

    def reserve(self, grant, digests):
        if self.reserved:
            return False
        self.reserved = True
        return True

    def put_policy(self, who, path, text):
        assert who == "installer" and self.reserved and path not in self.state
        self.state[path] = text
        return True


class Installation(unittest.TestCase):
    def test_readback_and_no_repeat(self):
        f = Fixture()
        self.assertEqual(len(installer.install(f)["installed"]), 2)
        self.assertEqual(f.state, installer.policies())
        self.assertEqual(installer.install(f)["installed"], [])

    def test_drift_identity_and_permissions(self):
        for fault in ("reader", "drift", "scope", "reservation"):
            f = Fixture()
            if fault == "reader":
                f.identities = ("installer", "installer")
            if fault == "drift":
                f.state[list(installer.policies())[-1]] = "other"
            if fault == "scope":
                f.capabilities = lambda *_: {"sudo"}
            if fault == "reservation":
                f.reserved = True
            before = f.state.copy()
            with self.assertRaises(PermissionError):
                installer.install(f)
            self.assertEqual(f.state, before)

    def test_lost_response(self):
        f = Fixture()
        put = f.put_policy

        def lose(*args):
            put(*args)
            raise TimeoutError

        f.put_policy = lose
        with self.assertRaises(TimeoutError):
            installer.install(f)
        with self.assertRaises(PermissionError):
            installer.install(f)
        self.assertEqual(len(f.state), 1)

    def test_live_issuer_is_unqualified(self):
        self.assertIsNone(release.ISSUER_QUALIFICATION)
        self.assertEqual(release.RELEASES, ())

    def test_release_binding(self):
        args = (release.PILOT, "a"*64, "create", "github")
        entry = (*args, 2059, "b"*64, 100, 200)
        with self.assertRaises(ValueError):
            release.check(*args, 150)
        with patch.object(release, "RELEASES", (entry,)):
            with self.assertRaises(ValueError):
                release.check(*args, 100)
        with patch.object(release, "RELEASES", (entry,)), patch.object(release, "ISSUER_QUALIFICATION", "b"*64):
            self.assertEqual(release.check(*args, 100), "b"*64)
            for altered in (("other", *args[1:]), (args[0], "b"*64, *args[2:]),
                            (*args[:2], "reconcile", "github"), (*args[:3], "blacksmith")):
                with self.assertRaises(ValueError):
                    release.check(*altered, 150)
            for now in (99, 200):
                with self.assertRaises(ValueError):
                    release.check(*args, now)
        with patch.object(release, "RELEASES", (entry, entry)):
            with self.assertRaises(ValueError):
                release.check(*args, 150)


if __name__ == "__main__":
    unittest.main()
