import unittest
from unittest.mock import Mock
import workspace_pilot as p


class Pilot(unittest.TestCase):
    def setUp(self):
        domain = unittest.mock.patch.multiple(p, TENANT="example.org", SERVICE_DOMAIN="example.org")
        domain.start()
        self.addCleanup(domain.stop)
        self.api = Mock()
        self.record = Mock()
        self.inputs = dict(client="123-abc.apps.googleusercontent.com",
                           subject="123456789012345678901", reader="reader@example.org", group="pilot@example.org",
                           secret="fixture", account_email="reader@sample.example.org")
        self.inputs["account"] = dict(type="service_account", client_email=self.inputs["account_email"],
                                      token_uri="https://oauth2.googleapis.com/token",
                                      private_key="fixture", private_key_id="fixture")
        self.config, self.role = p.plan(self.inputs["client"], self.inputs["subject"], self.inputs["reader"], self.inputs["group"])
        self.before = {"jwt-staff/": {"accessor": "original"}}
        self.after = {**self.before, p.MOUNT + "/": dict(type="jwt", description=p.LABEL,
                      accessor="pilot", uuid="id", config={"max_lease_ttl": 300})}
        self.api.read.side_effect = [self.before, self.after, self.config, self.after,
                                     self.role, self.after, self.after]
        self.api.list.return_value = ["workspace-check"]

    def run_install(self):
        p.install(self.api, self.record, **self.inputs)

    def test_only_pilot(self):
        self.run_install()
        self.assertEqual([c.args[0] for c in self.api.write.call_args_list],
                         ["sys/auth/oidc-workspace", "auth/oidc-workspace/config",
                          "auth/oidc-workspace/role/workspace-check"])
        self.assertTrue(self.role["token_no_default_policy"])
        self.assertNotIn("token_policies", self.role)
        self.assertEqual(self.role["bound_claims"]["groups"], ["pilot@example.org"])
        self.record.configured.assert_called_once_with(("pilot", "id"))

    def test_existing(self):
        self.api.read.side_effect = [self.after]
        with self.assertRaises(ValueError):
            self.run_install()
        self.api.write.assert_not_called()

    def test_bad_reader(self):
        self.inputs["reader"] = "other@example.net"
        with self.assertRaises(ValueError):
            self.run_install()
        self.api.write.assert_not_called()

    def test_group_pin(self):
        self.record.begin.side_effect = PermissionError()
        with self.assertRaises(PermissionError):
            self.run_install()
        self.record.begin.assert_called_once_with(
            p.MOUNT, self.inputs["client"], self.inputs["subject"], self.inputs["reader"],
            self.inputs["group"], self.inputs["account_email"], "fixture")
        self.api.write.assert_not_called()

    def test_privilege_drift(self):
        self.role["token_policies"] = ["staff-write"]
        with self.assertRaises(ValueError):
            self.run_install()
        self.record.configured.assert_not_called()

    def test_redaction(self):
        self.config["provider_config"]["gsuite_service_account"] = "unexpected"
        with self.assertRaises(ValueError):
            self.run_install()
        self.assertEqual(self.api.write.call_count, 2)

    def test_owner_refusal(self):
        self.api.read.side_effect = [self.after]
        self.record.authorize_removal.side_effect = PermissionError()
        with self.assertRaises(PermissionError):
            p.withdraw(self.api, self.record)
        self.api.delete.assert_not_called()

    def test_remove(self):
        self.api.read.side_effect = [self.after, self.after, self.after, self.before]
        p.withdraw(self.api, self.record)
        self.api.delete.assert_called_once_with("sys/auth/oidc-workspace")
        self.record.removed.assert_called_once_with(("pilot", "id"))
