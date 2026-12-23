"""Exercise native approval with an offline OpenBao transcript."""
from dataclasses import replace
from pathlib import Path
import runpy
import sqlite3
import unittest
from unittest.mock import Mock

from approved_credit import Award, Awards, Pending
from staff_decision import StaffDecisions, PREFIX, SCOPE


class Decision(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", isolation_level=None)
        self.addCleanup(self.db.close)
        self.entity = "11111111-1111-1111-1111-111111111111"
        self.approver = self.entity
        self.time = 1000
        self.decisions = StaffDecisions(self.db, self.entity, clock=lambda: self.time)
        self.award = Award("award_" + "a"*32, "c00001", "customer", "contract", 5000, "staff")
        module = Path(__file__).resolve().parents[2] / "ansible/roles/gateway-runner/files/platform-reef-native-approval"
        self.native = runpy.run_path(str(module))
        self.native["make_api"] = Mock(return_value=self.api)
        self.native["authorize_staff"] = Mock()
        self.cleanup = False
        self.changed = False

    def api(self, method, path, token, body=None):
        if method == "POST" and path.startswith(PREFIX + "/"):
            self.path, self.terms = path, body["data"]
            self.assertEqual(path, PREFIX + "/" + self.terms["request_sha256"])
            self.assertEqual(body["options"], {"cas": 0})
        elif method == "GET" and path == self.path:
            return dict(wrap_info=dict(creation_path=path, ttl=240,
                                       token="test-wrapper", accessor="test-accessor"))
        elif path == "sys/control-group/request":
            done = self.native["authorize_staff"].called
            return dict(data=dict(request_path=self.path, request_operation="read", approved=done,
                                  authorizations=[dict(entity_id=self.approver)] if done else []))
        elif path == "sys/wrapping/unwrap":
            return dict(data=dict(data=self.terms | ({"operation": "other"} if self.changed else {})))
        elif method == "DELETE" and path == self.path.replace("/data/", "/metadata/"):
            self.cleanup = True
        else:
            self.fail("unexpected API operation")

    def approve(self):
        return self.decisions.approve(self.award, self.native, "fixture", "test-requester", Mock())

    def test_bound_once_then_read_only(self):
        key = self.approve()
        self.assertTrue(self.cleanup)
        self.assertEqual(tuple(self.native["authorize_staff"].call_args.kwargs["scope"]), SCOPE)
        self.assertTrue(self.decisions.samuel_approved(key, self.award))
        for change in (dict(cents=1), dict(account="c00002"), dict(expires=2000000)):
            self.assertRaises(Pending, self.decisions.samuel_approved, key, replace(self.award, **change))
        self.time += 240
        self.assertFalse(self.decisions.samuel_approved(key, self.award))
        self.assertTrue(self.decisions.approval_still_valid(key, self.award))
        self.db.execute("UPDATE staff_decisions SET revoked=1")
        self.assertRaises(Pending, self.decisions.approval_still_valid, key, self.award)

    def test_wrong_approver_or_changed_request(self):
        self.approver = "other"
        self.assertRaises(Pending, self.approve)
        self.assertTrue(self.cleanup)
        self.approver = self.entity
        self.native["authorize_staff"].reset_mock()
        self.changed = True
        self.assertRaises(Pending, self.approve)
        self.assertEqual(self.db.execute("SELECT count(*) FROM staff_decisions").fetchone()[0], 0)

    def test_last_check_after_contract_read(self):
        key = self.approve()
        authority = Mock()
        authority.samuel_approved = self.decisions.samuel_approved
        for check in ("exclusive_owner", "no_collection", "schedule_supported"):
            getattr(authority, check).return_value = True
        authority.now_ms.return_value = self.time * 1000
        journal = Awards(self.db, authority)
        self.assertFalse(self.decisions.issuance_current(self.award))
        observed = []

        def preflight(award):
            observed.append(self.decisions.issuance_current(award))
            self.time += 240
            observed.append(self.decisions.issuance_current(award))
            raise Pending()

        authority.add_credit_once.side_effect = preflight
        self.assertRaises(Pending, journal.send, self.award, key)
        self.assertEqual(observed, [True, False])
