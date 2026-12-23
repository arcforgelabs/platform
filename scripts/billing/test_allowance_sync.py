"""Gateway-to-tenant control loop with no real credentials or traffic."""
import json
import unittest
from unittest.mock import patch

from allowance_sync import drain, install, Held, cycle
import test_allowance_import as fixture


class Sync(unittest.TestCase):
    def setUp(self):
        self.f = f = fixture.Imports("test_import_then_daily_actual")
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.args = (f.w, f.auth, f.pool)
        self.grant = json.loads(f.w.db.execute("SELECT quote FROM holds").fetchone()[0])
        self.env = dict(allowance=self.grant, signature="0"*128)
        f.auth.install_verified.return_value = True
        self.owner = self.grant["account"]
        self.status = "observed"
        self.requests = []
        mock = patch("allowance_sync._post", side_effect=self.reply)
        mock.start()
        self.addCleanup(mock.stop)

    def reply(self, creds, op, raw):
        request = json.loads(raw)
        self.requests.append(op)
        result = dict(allowanceId=self.f.pool, closed=op == "close", consumed=int(op == "close"))
        if op == "slot":
            if self.status == "lost":
                raise TimeoutError
            result = self.f.slot(held=self.status == "held")
        return dict(nonce=request["nonce"], account=self.owner, result=result)

    def test_recover_without_resend(self):
        self.assertEqual(install(*self.args[:2], self.env), 0)
        self.status = "lost"
        self.assertRaises(Held, drain, *self.args)
        self.assertEqual(self.f.totals(), (74100, 494, 1))
        self.status = "held"
        self.assertTrue(drain(*self.args))
        self.assertEqual(self.f.totals(), (37050, 247, 2))
        self.assertRaises(Held, install, *self.args[:2], self.env)
        self.status = "observed"
        self.assertFalse(drain(*self.args))
        self.assertFalse(drain(*self.args))
        self.assertEqual(self.requests.count("install"), 1)
        self.assertEqual(self.f.totals(), (37050, 247, 2))

    def test_cross_tenant_and_changed_terms(self):
        self.owner = "c00002"
        self.assertRaises(Held, drain, *self.args)
        self.assertEqual(self.f.totals(), (74100, 494, 1))
        self.env["allowance"]["calls"] = 3
        self.assertRaises(Held, install, *self.args[:2], self.env)
        self.assertEqual(self.requests, ["close"])

    def test_tick_drains_revoked_then_imports_late_without_new_plan(self):
        args = (*self.args[:2], self.owner)
        self.assertEqual(cycle(*args), "reserved")
        self.assertFalse(self.requests)
        self.f.auth.current_plan.reset_mock()
        self.f.auth.current_plan.return_value = None
        self.status = "held"
        self.assertEqual(cycle(*args), "awaiting_usage")
        self.f.auth.current_plan.assert_called_once_with(self.owner)
        self.status = "observed"
        self.assertEqual(cycle(*args), "stopped")
        self.assertEqual(self.requests, ["close", "slot", "close", "slot"])

    def test_tick_new_install_then_no_duplicate(self):
        self.f.close(0)
        self.f.auth.current_plan.return_value = (self.f.f.a.job, 1, self.f.terms)
        args = (*self.args[:2], self.owner)
        def installed(creds, op, raw):
            self.f.pool = json.loads(raw)["payload"]["allowance"]["allowanceId"]
            return self.reply(creds, op, raw)
        with patch("allowance_sync._post", side_effect=installed):
            self.assertEqual(cycle(*args), "installed")
            self.assertEqual(cycle(*args), "reserved")
        self.assertEqual(self.requests, ["install"])
