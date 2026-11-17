#!/usr/bin/env python3
"""Tests for files/cloud_audit.py. No network: a fake http() answers from
canned, synthetic provider replies.

    python3 -I ansible/roles/wazuh-manager/tests/test-cloud-audit.py
"""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "files", "cloud_audit.py")


def load(tmp):
    os.environ.update(CLOUD_AUDIT_STATE=tmp + "/state", CLOUD_AUDIT_LOGS=tmp + "/logs",
                      CLOUD_AUDIT_TEXTFILE=tmp + "/textfile")
    os.environ.pop("CREDENTIALS_DIRECTORY", None)
    for d in ("state", "logs", "textfile", "creds"):
        os.makedirs(os.path.join(tmp, d), exist_ok=True)
    loader = importlib.machinery.SourceFileLoader("cloud_audit", SRC)
    spec = importlib.util.spec_from_loader("cloud_audit", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    mod.CREDS = os.path.join(tmp, "creds")
    return mod


def lines(tmp, source):
    with open(os.path.join(tmp, "logs", source + ".json"), encoding="utf-8") as f:
        return [json.loads(x)["cloud_audit"] for x in f]


class LinodeTest(unittest.TestCase):
    def test_events_logins_and_cursor(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = load(tmp)
            calls = []
            logins = [{"id": 1, "datetime": "2026-10-26T01:00:00", "ip": "203.0.113.1",
                       "username": "samuel", "status": "successful", "restricted": False}]
            tickets = [{"id": 500, "summary": "SMTP restrictions", "opened": "2026-10-20T00:00:00",
                        "opened_by": "samuel", "entity": None}]

            def http(method, url, headers=None, data=None):
                calls.append(url)
                if "/account/events" in url:
                    return {"pages": 1, "data": [
                        {"id": 10, "action": "password_reset", "created": "2026-10-26T02:00:00",
                         "username": "samuel", "status": "finished",
                         "entity": {"type": "linode", "label": "bao-1"}, "message": ""},
                        {"id": 11, "action": "linode_boot", "created": "2026-10-26T02:01:00",
                         "username": "breakglass-1", "status": "finished",
                         "entity": {"type": "linode", "label": "bao-1"}, "message": "rescue"},
                    ]}
                if "/support/tickets" in url:
                    return {"data": list(tickets)}
                return {"data": list(logins)}

            m.http = http
            env = {"LINODE_TOKEN": "fake"}
            # First run: the login baseline is learned, not alerted.
            self.assertEqual(m.poll_linode(env), 2)
            recs = lines(tmp, "linode")
            self.assertEqual([r["action"] for r in recs], ["password_reset", "linode_boot"])
            self.assertEqual(recs[1]["breakglass"], "yes")
            self.assertNotIn("breakglass", recs[0])
            # Second run: same events are not repeated; a new login from a
            # new address is flagged, a known address is not.
            logins.append({"id": 2, "datetime": "2026-10-26T03:00:00", "ip": "198.51.100.7",
                           "username": "samuel", "status": "successful", "restricted": False})
            logins.append({"id": 3, "datetime": "2026-10-26T03:05:00", "ip": "203.0.113.1",
                           "username": "samuel", "status": "successful", "restricted": False})
            self.assertEqual(m.poll_linode(env), 2)
            recs = lines(tmp, "linode")[2:]
            self.assertEqual([(r["kind"], r.get("first_seen_ip")) for r in recs],
                             [("login", "yes"), ("login", None)])
            # The first run learned ticket 500; a new open ticket goes out once.
            tickets.append({"id": 501, "summary": "Emergency Maintenance - Host Downtime",
                            "opened": "2026-10-26T04:00:00", "opened_by": "linode",
                            "entity": {"type": "linode", "label": "prod-forge-gateway"}})
            self.assertEqual(m.poll_linode(env), 1)
            rec = lines(tmp, "linode")[-1]
            self.assertEqual((rec["kind"], rec["id"], rec["target"], rec["message"], rec["time"]),
                             ("ticket", "501", "prod-forge-gateway", "Emergency Maintenance - Host Downtime", "2026-10-26T04:00:00Z"))
            self.assertEqual(m.poll_linode(env), 0)
            self.assertNotIn("fake", open(os.path.join(tmp, "logs", "linode.json")).read())


    def test_a_token_that_may_not_read_tickets_still_sends_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = load(tmp)

            def http(method, url, headers=None, data=None):
                if "/support/tickets" in url:
                    raise m.urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
                if "/account/events" in url:
                    return {"pages": 1, "data": [{"id": 20, "action": "host_reboot", "created": "2026-11-17T00:49:00",
                                                  "username": None, "status": "finished",
                                                  "entity": {"type": "linode", "label": "prod-forge-gateway"}, "message": ""}]}
                return {"data": []}

            m.http = http
            self.assertEqual(m.poll_linode({"LINODE_TOKEN": "fake"}), 1)
            self.assertEqual(lines(tmp, "linode")[0]["action"], "host_reboot")
            self.assertNotIn("ticket_ids", json.load(open(os.path.join(tmp, "state", "linode.cursor"))))


class CloudflareTest(unittest.TestCase):
    def test_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = load(tmp)

            def http(method, url, headers=None, data=None):
                return {"result_info": {"total_pages": 1}, "result": [
                    {"id": "a1", "when": "2026-11-02T00:00:00Z", "action": {"type": "rec_add", "result": True},
                     "actor": {"id": "other", "email": "x@example.test", "type": "user", "ip": "203.0.113.9"},
                     "resource": {"type": "DNS_record", "id": "r"}, "metadata": {"zone_name": "arcforge.au"}},
                    {"id": "a2", "when": "2026-11-02T00:00:01Z", "action": {"type": "rec_add", "result": True},
                     "actor": {"id": "tofu", "type": "token"}, "resource": {"type": "DNS_record", "id": "r"}},
                    {"id": "a3", "when": "2026-11-02T00:00:02Z", "action": {"type": "update", "result": True},
                     "actor": {"id": "master", "type": "token"}, "resource": {"type": "zone", "id": "z"}},
                ]}

            m.http = http
            env = {"CLOUDFLARE_TOKEN": "fake", "CLOUDFLARE_ACCOUNT_ID": "acc",
                   "CLOUDFLARE_TOFU_ACTOR_IDS": "tofu", "CLOUDFLARE_RETIRED_TOKEN_IDS": "master@2026-11-01"}
            self.assertEqual(m.poll_cloudflare(env), 3)
            recs = lines(tmp, "cloudflare")
            self.assertEqual(recs[0].get("dns_by_other"), "yes")
            self.assertIsNone(recs[1].get("dns_by_other"))
            self.assertEqual(recs[0].get("zone"), "arcforge.au")
            self.assertEqual(recs[1].get("by_tofu"), "yes")
            self.assertEqual(recs[0].get("by_tofu"), "no")
            self.assertEqual(recs[2].get("retired_token"), "yes")
            self.assertEqual(m.poll_cloudflare(env), 0)  # cursor and ids: no repeats


class TailscaleTest(unittest.TestCase):
    def test_actions(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = load(tmp)

            def http(method, url, headers=None, data=None):
                if url.endswith("/oauth/token"):
                    self.assertIn(b"client_secret=fake", data)
                    return {"access_token": "tok"}
                # Record shape from the audit log reference: the verb is in
                # "action"; "type" is CONFIG.
                tok = lambda g, actor: {"eventGroupID": g, "origin": "API", "action": "CREATE", "type": "CONFIG",
                                        "actor": {"id": actor, "type": "OAUTH_CLIENT"},
                                        "target": {"type": "OAUTH_ACCESS_TOKEN", "id": g},
                                        "eventTime": "2026-10-26T04:01:00Z"}
                return {"logs": [{"eventGroupID": "g1", "origin": "ADMIN_UI", "action": "UPDATE", "type": "CONFIG",
                                  "actor": {"loginName": "samuel@example.test", "type": "USER"},
                                  "target": {"type": "TAILNET", "property": "ACL", "name": "arcforge.au"},
                                  "old": "secret-ish", "new": "secret-ish",
                                  "eventTime": "2026-10-26T04:00:00Z"},
                                 tok("g2", "kSelf1CNTRL"), tok("g3", "kTofu1CNTRL"), tok("g4", "kOther1CNTRL")]}

            m.http = http
            env = {"TAILSCALE_CLIENT_ID": "kSelf1CNTRL", "TAILSCALE_CLIENT_SECRET": "fake",
                   "TAILSCALE_KNOWN_TOKEN_CLIENTS": "kTofu1CNTRL"}
            n = m.poll_tailscale(env)
            self.assertEqual(n, 4)
            recs = lines(tmp, "tailscale")
            rec = recs[0]
            self.assertEqual(rec["action"], "TAILNET.ACL.UPDATE")
            self.assertNotIn("old", rec)
            self.assertNotIn("new", rec)
            self.assertNotIn("known_client", rec)
            self.assertEqual(recs[1]["action"], "OAUTH_ACCESS_TOKEN.-.CREATE")
            self.assertEqual([r["known_client"] for r in recs[1:]], ["yes", "yes", "no"])
            self.assertEqual(m.poll_tailscale(env), 0)  # cursor and ids: no repeats

    def test_older_shape_type_as_verb(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = load(tmp)
            m.http = lambda method, url, headers=None, data=None: (
                {"access_token": "tok"} if url.endswith("/oauth/token") else
                {"logs": [{"eventGroupID": "g1", "type": "UPDATE", "target": {"type": "NODE", "property": "TAGS"},
                           "eventTime": "2026-10-26T04:00:00Z"}]})
            m.poll_tailscale({"TAILSCALE_CLIENT_ID": "id", "TAILSCALE_CLIENT_SECRET": "fake"})
            self.assertEqual(lines(tmp, "tailscale")[0]["action"], "NODE.TAGS.UPDATE")


class MainTest(unittest.TestCase):
    def test_missing_creds_skip_and_heartbeat(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = load(tmp)
            with open(os.path.join(m.CREDS, "linode.env"), "w") as f:
                f.write("LINODE_TOKEN=fake\n")
            m.http = lambda *a, **k: {"pages": 1, "data": []}
            self.assertEqual(m.main(["x"]), 0)
            prom = open(os.path.join(tmp, "textfile", "cloud_audit_linode.prom")).read()
            self.assertIn('cloud_audit_last_success_timestamp{source="linode"}', prom)
            self.assertFalse(os.path.exists(os.path.join(tmp, "textfile", "cloud_audit_cloudflare.prom")))


if __name__ == "__main__":
    sys.exit(unittest.main())
