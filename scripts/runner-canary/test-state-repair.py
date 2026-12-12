"""Only the independently observed canary firewall may enter a repair candidate."""
import hashlib
from pathlib import Path
import runpy
import unittest
from uuid import UUID

from writer import Refused


repair = runpy.run_path(str(Path(__file__).with_name("prepare-state-repair.py")))
prepare, encoded = repair["prepare"], repair["encoded"]


class Repair(unittest.TestCase):
    def setUp(self):
        module = 'module.gateway["b4m6qz"].module.host'
        host = {"label": "pilot", "region": "ap-southeast", "type": "g6-standard-2"}
        self.lineage, self.effect = UUID(int=4), UUID(int=5)
        self.attributes = dict(host, id="901", firewall_id=None, resize_disk=False, migration_type="")
        self.state = {"version": 4, "serial": 7, "lineage": str(self.lineage), "resources": [
            {"mode": "managed", "type": kind, "name": "gateway", "module": module,
             "instances": [{"attributes": attributes}]}
            for kind, attributes in (
                ("linode_instance", self.attributes), ("linode_firewall", {"id": "61", "label": "pilot-fw"}),
            )
        ]}
        self.plan = {"resource_changes": [
            {"address": f"{module}.{kind}.gateway", "change": {"actions": ["create"], "after": settings}}
            for kind, settings in (
                ("linode_instance", dict(host, resize_disk=True, migration_type="warm")),
                ("linode_firewall", {"label": "pilot-fw"}),
            )
        ]}
        self.lookup = self.page(dict(host, id=901, status="running"))
        self.attachment = self.page({"id": 61, "label": "pilot-fw"})
        self.dropped = {"effect": str(self.effect), "provider_id": 901}
        self.digest = hashlib.sha256(encoded(self.plan["resource_changes"])).hexdigest()

    @staticmethod
    def page(row):
        return {"page": 1, "pages": 1, "results": 1, "data": [row]}

    def run_repair(self):
        return prepare(self.state, self.plan, self.lookup, self.attachment, self.dropped,
                       slot="b4m6qz", effect=self.effect, lineage=self.lineage, serial=7, changes_sha256=self.digest)

    def test_repair_changes_only_import_omissions_and_serial(self):
        candidate, receipt = self.run_repair()
        self.assertEqual(receipt["fields"], ["firewall_id", "migration_type", "resize_disk"])
        self.assertEqual(candidate["serial"], 8)
        self.assertEqual(candidate["resources"][1], self.state["resources"][1])
        values = candidate["resources"][0]["instances"][0]["attributes"]
        self.assertEqual(values, self.attributes | {"firewall_id": 61, "migration_type": "warm", "resize_disk": True})
        self.assertIsNone(self.attributes["firewall_id"])

    def test_wrong_firewall_wrong_drop_and_stale_state_are_refused(self):
        self.attachment["data"][0]["id"] = 99
        with self.assertRaisesRegex(Refused, "attached firewall differs"):
            self.run_repair()
        self.attachment["data"][0]["id"] = 61
        self.dropped["provider_id"] = 902
        with self.assertRaisesRegex(Refused, "same box"):
            self.run_repair()
        self.dropped["provider_id"] = 901
        self.state["serial"] = 8
        with self.assertRaisesRegex(Refused, "serial or lineage"):
            self.run_repair()


if __name__ == "__main__":
    unittest.main()
