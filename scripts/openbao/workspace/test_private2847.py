import json
import os
import time
import unittest

import attended
import audit2847
import private2847 as private


class Workstation(unittest.TestCase):
    def packet(self):
        now = int(time.time())
        return private.install(
            web=dict(project_id=private.PROJECT, client_id="12-abc.apps.googleusercontent.com",
                     client_secret="fixture", redirect_uris=[private.CALLBACK]),
            account=dict(project_id=private.PROJECT, client_email=private.ACCOUNT,
                         private_key_id="c"*40, type="service_account", private_key="fixture",
                         token_uri="https://oauth2.googleapis.com/token"),
            approved_client="12-abc.apps.googleusercontent.com", approved_key="c"*40,
            reader="openbao-reader@" + private.pilot.TENANT, group="openbao-pilot@" + private.pilot.TENANT,
            subject="123456789012", group_id="group12345", source="a"*40,
            cluster="fixture", node=2, review="b"*64, start=now-1, end=now+290)

    def test_private_pipe_matches_installed_parser(self):
        packet = self.packet()
        r,w = os.pipe()
        with os.fdopen(r,"rb") as read, os.fdopen(w,"wb") as write:
            packet.deliver(write, approved=packet.approval, release=packet.source)
            line = read.readline()
            with self.assertRaises(ValueError):
                packet.deliver(write, approved=packet.approval, release=packet.source)
        value = json.loads(line)
        self.assertEqual(line, private.raw(value)+b"\n")
        attended.check(value["order"], value["inputs"], packet.source, packet.approval, "install")

    def test_wrong_release_or_approval_burns_packet(self):
        for field in ("release", "approved"):
            packet = self.packet()
            pins = dict(release=packet.source, approved=packet.approval)
            pins[field] = "0"*len(pins[field])
            with self.assertRaises(ValueError):
                packet.deliver(None, **pins)
            self.assertFalse(packet._body)

    def test_no_empty_or_truncated_evidence(self):
        now = int(time.time())
        with self.assertRaises(ValueError):
            audit2847.checks(now-301,now,2)
        closure = audit2847.checks(now-300,now,2)["queries"]["closure"]
        self.assertIn('logical="response.data.error"', closure)
        self.assertGreaterEqual(closure.count('| logical=""'), 8)
        def batch(*rows):
            return dict(metadata=dict(resultsTruncated=False), data=list(rows))
        evidence = dict(writes=batch(*[dict(labels=dict(ph=t),value=3) for t in ("request","response")]),
                        closure=batch())
        self.assertFalse(audit2847.verified(evidence))
        evidence["closure"] = batch(dict(labels={},value=1))
        self.assertTrue(audit2847.verified(evidence))
        evidence["closure"]["metadata"]["resultsTruncated"] = True
        with self.assertRaises(ValueError):
            audit2847.verified(evidence)
