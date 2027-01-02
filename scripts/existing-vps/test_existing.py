import json
import os
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import access
import inventory


class Existing(unittest.TestCase):
    def test_temporary_credentials(self):
        with patch.dict(os.environ, dict(PATH="test", INVENTORY_ACCESS_KEY_ID="id",
                                         INVENTORY_SECRET_ACCESS_KEY="key", INVENTORY_PASSPHRASE="x"*32,
                                         TF_CLI_ARGS="-lock=false", AWS_SESSION_TOKEN="ambient"), clear=True):
            with self.assertRaises(KeyError):
                inventory.environment("INVENTORY")
            os.environ["INVENTORY_SESSION_TOKEN"] = "scoped"
            env = inventory.environment("INVENTORY")
            self.assertEqual(env["AWS_SESSION_TOKEN"], "scoped")
            self.assertNotIn("TF_CLI_ARGS", env)

    def setUp(self):
        self.server, self.disk, self.tunnel = [f"{i:08}-1111-1111-1111-111111111111" for i in range(1, 4)]
        self.owner = dict(owner="arcforgelabs", active=True, box="b00001", generation=2,
                          server_id=self.server, account="c00001")
        host = "prod-gw-b00001-02"
        self.rows = {"b00001": dict(account="c00001", host=host, linode_id=None,
                                    public_ips=["192.0.2.1"], server_id=self.server,
                                    tunnel_id=self.tunnel, support_open=True, ssh_group_support=False,
                                    support_expiry="20990101000000", backup_bucket="omitted")}
        self.responses = {
            "/v2/instances/" + self.server: dict(instance=dict(
                id=self.server, label=host, main_ip="192.0.2.1", region="syd",
                power_status="running", status="active", extra="omitted")),
            "/v2/blocks/" + self.disk: dict(block=dict(
                id=self.disk, label=host + "-worktrees", size_gb=40, block_type="high_perf",
                attached_to_instance=self.server, region="syd")),
            "/client/v4/accounts/" + "a"*32 + "/cfd_tunnel/" + self.tunnel:
                dict(success=True, result=dict(id=self.tunnel, status="healthy")),
        }

    def read(self):
        def command(folder, env, *args):
            self.assertEqual(env["TF_WORKSPACE"], "box-b00001")
            self.assertNotIn("TF_CLI_ARGS", env)
            self.assertIn("use_lockfile", Path(folder, "main.tf").read_text())
            if args[0] == "init":
                return
            self.assertEqual(args, ("output", "-json", "gateways"))
            return json.dumps(self.rows)

        with patch("inventory.tofu", command), patch("inventory.environment", return_value={}), \
                patch("inventory.get", lambda host, path, key: self.responses[path]):
            return inventory.project(self.owner, "a"*32, self.disk, 40)

    def test_projection(self):
        result = self.read()
        self.assertNotIn("omitted", json.dumps(result))
        self.assertEqual(result["workDisk"]["attached_to_instance"], self.server)
        self.assertEqual(result["tunnel"]["id"], self.tunnel)

    def test_stop(self):
        for record, field, wrong in [
            (self.owner, "owner", "other"), (self.owner, "generation", 1),
            (self.responses["/v2/blocks/" + self.disk]["block"], "attached_to_instance", self.disk),
            (self.responses["/v2/blocks/" + self.disk]["block"], "size_gb", 30),
            (self.rows["b00001"], "tunnel_id", "bad"),
            (self.rows, "b00002", {}),
        ]:
            with self.subTest(field=field), patch.dict(record, {field: wrong}), self.assertRaises(ValueError):
                self.read()

    def test_saved_plan(self):
        variables = dict(account_id="a"*32)
        identity = dict(selection=dict(box="b00001"), variables=variables, disk=self.disk)
        plan = dict(terraform_version="1.13.1", variables=dict(account_id=dict(value="a"*32)),
                    resource_changes=[dict(mode="managed", address=name + ".admin",
                                           change=dict(actions=["create"], after=variables))
                                      for name in access.RESOURCES])
        calls = []

        def command(folder, env, *args, **kwargs):
            calls.append(args[0])
            path = folder / "private.plan"
            if "-out=private.plan" in args:
                path.write_bytes(b"saved")
            if args[0] == "show":
                return json.dumps(plan)
            if args[0] == "apply":
                self.assertEqual(path.read_bytes(), b"saved")
                self.assertEqual(args[-1], "private.plan")

        args = (dict, "b"*40, "deploy-1")
        with patch("access.current", return_value=(identity, time.time())) as read, \
                patch("access.tofu", command), patch("access.prepare"), \
                patch("access.environment", return_value={}), \
                patch.dict(os.environ, CLOUDFLARE_WRITE="fake", CLOUDFLARE_READ="fake"):
            receipt, _, saved = access.run(*args)
            for other, payload in [(receipt, b"changed"), (dict(receipt, deploy="other"), saved)]:
                with self.assertRaises(ValueError):
                    access.run(*args, approved=other, saved=payload)
            change = plan["resource_changes"][0]["change"]
            with patch.dict(change, actions=["delete", "create"]), self.assertRaises(ValueError):
                access.run(*args, approved=receipt, saved=saved)
            read.side_effect = [(identity, time.time()), (dict(identity, disk="changed"), time.time())]
            with self.assertRaises(ValueError):
                access.run(*args, approved=receipt, saved=saved)
            self.assertNotIn("apply", calls)
            read.side_effect = None
            access.run(*args, approved=receipt, saved=saved)
            self.assertEqual(calls[-4:], ["init", "show", "apply", "plan"])
