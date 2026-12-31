#!/usr/bin/env python3
"""Offline fixed purge contract: main -> real HTTP/S3 owners -> fake curl.

No network, credentials, installed paths or provider operations. The directory
trust boundary is injected for a private test directory; root admission and
unsafe receipt directories have separate checks. Does not prove R2 acceptance
of item-write listing or the installed curl's signing implementation.
"""
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import stat
import tempfile
import unittest
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader("purge_mint", str(HERE / "mint-token"))
mt = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(mt)
NOW = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
NEW_ID, WRITER_ID = "a" * 32, "b" * 32
MINTER, VALUE = "M" * 40, "V" * 40
R2_HOST = f"{mt.ACCOUNT_ID}.r2.cloudflarestorage.com"


def is_r2(url):
    return urllib.parse.urlsplit(url).hostname == R2_HOST


FAKE = r'''#!/usr/bin/env python3
import hashlib, json, os, signal, sys, time, urllib.parse
from pathlib import Path
from xml.sax.saxutils import escape
root = Path(os.environ["PURGE_TEST_STATE"])
args = sys.argv[1:]
data = sys.stdin.buffer.read()
state = json.loads((root / "state").read_text())
mode = state.get("mode", "")
url = next(a for a in args if a.startswith("https://"))
method = args[args.index("--request") + 1]
body = json.loads(data) if "--data-binary" in args else None
# Never capture raw config or API response, even with synthetic credentials.
call = {"args": args, "method": method, "url": url, "body": body}
is_r2 = urllib.parse.urlsplit(url).hostname == EXPECTED_R2_HOST
if is_r2:
    expected = ('user = "' + 'a'*32 + ':' + hashlib.sha256(('V'*40).encode()).hexdigest() + '"\n').encode()
    assert data == expected
    assert args[args.index("--config")+1] == "-"
    assert "--ipv4" in args and "--location" not in args
else:
    config = Path(args[args.index("--config")+1])
    assert config.read_text() == 'header = "Authorization: Bearer ' + 'M'*40 + '"\n'
    assert config.stat().st_mode & 0o777 == 0o600
    assert "/user/tokens" in url and "/accounts/" not in url
with (root / "calls").open("a") as output:
    output.write(json.dumps(call) + "\n")
def save():
    (root / "state").write_text(json.dumps(state))
def reply(result, info=None):
    response = {"success": True, "result": result}
    if info is not None:
        response["result_info"] = info
    print(json.dumps(response) + "\n200", end="")
    sys.exit(0)
def unknown():
    print("secret-reflection-do-not-print", file=sys.stderr)
    sys.exit(28)
if not is_r2:
    if method == "GET" and url.endswith("/permission_groups"):
        reply([{"id": "item-write", "name": "Workers R2 Storage Bucket Item Write", "scopes": ["com.cloudflare.edge.r2.bucket"]}])
    if method == "GET" and "?per_page=" in url:
        page = int(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["page"][0])
        rows = [{"id": "b"*32, "name": "c0test-gw-backups"}]
        if state.get("minted") and not state.get("revoked"):
            rows.append({"id": "a"*32, "name": "c0test-gw-backups-purge"})
        if mode == "collision":
            rows.append({"id": "c"*32, "name": "c0test-gw-backups-purge"})
        if mode == "tokens-empty" and not state.get("minted"):
            rows = []
        per_page = 50
        if mode in ("collision-page-two", "tokens-multipage", "tokens-total-changed", "tokens-duplicate-page"):
            per_page = 5
            rows += [{"id": '%032x' % number, "name": 'other-%d' % number} for number in range(1, 7)]
            if mode == "collision-page-two":
                rows[-1]["name"] = "c0test-gw-backups-purge"
        total = len(rows)
        rows = rows[(page-1)*per_page:page*per_page]
        info = {"page": page, "per_page": per_page, "count": len(rows), "total_count": total}
        if mode == "tokens-no-progress":
            rows = []
            info.update(count=0, total_count=51)
        if mode == "tokens-wrong-count":
            info["count"] += 1
        if mode == "tokens-short-page":
            info["total_count"] = 51
        if mode == "tokens-wrong-page":
            info["page"] = 2
        if mode == "tokens-wrong-per-page":
            info["per_page"] = 0
        if mode == "tokens-bool-total":
            info["total_count"] = True
        if mode == "tokens-missing-total":
            del info["total_count"]
        if mode == "tokens-wrong-total-pages":
            info["total_pages"] = 2
        if mode == "tokens-total-changed" and page == 2:
            info["total_count"] += 1
        if mode == "tokens-duplicate-page" and page == 2:
            rows[-1]["id"] = 'b'*32
        if mode == "revoke-truncated-inventory" and state.get("revoked"):
            info["total_count"] += 1  # a missing row is NOT verified absence
        reply(rows, info)
    if method == "GET" and url.endswith("/" + "a"*32):
        assert state.get("minted") and not state.get("revoked")
        token = state["mint_body"]
        token.update(id='a'*32, status='active', issued_on='2026-12-02T10:00:00Z')
        token["policies"][0]["id"] = 'provider-policy-id'
        token["policies"][0]["permission_groups"][0].update(
            name='Workers R2 Storage Bucket Item Write', meta={"description": "item writer"})
        if mode == "policy-wrong-id": token["id"] = 'b'*32
        if mode == "policy-wrong-name": token["name"] = 'c0test-gw-backups'
        if mode == "policy-status": token["status"] = 'disabled'
        if mode == "policy-no-status": del token["status"]
        if mode == "policy-not-before": token["not_before"] = '2026-12-02T11:00:00Z'
        if mode == "policy-expiry": token["expires_on"] = '2026-12-03T11:00:00Z'
        if mode == "policy-no-expiry": del token["expires_on"]
        if mode == "policy-naive-expiry": token["expires_on"] = '2026-12-02T11:00:00'
        if mode == "policy-ip": token["condition"]["request_ip"]["in"] = ['0.0.0.0/0']
        if mode == "policy-extra-ip": token["condition"]["request_ip"]["in"].append('::/0')
        if mode == "policy-no-condition": del token["condition"]
        if mode in ('policy-resource', 'policy-account'):
            resource = next(iter(token["policies"][0]["resources"]))
            resource = resource.replace('c0test-gw-backups', '*') if mode == 'policy-resource' else resource.replace('fdc03af65091401927c0557d895df743', '0'*32)
            token["policies"][0]["resources"] = {resource: '*'}
        if mode == "policy-permission": token["policies"][0]["permission_groups"][0]["id"] = 'account-write'
        if mode == "policy-permission-name": token["policies"][0]["permission_groups"][0]["name"] = 'Account Write'
        if mode == "policy-extra-permission": token["policies"][0]["permission_groups"].append({"id": 'account-write'})
        if mode == "policy-extra-policy": token["policies"].append(token["policies"][0].copy())
        if mode == "policy-effect": token["policies"][0]["effect"] = 'deny'
        if mode == "policy-extra-field": token["policies"][0]["extra_grant"] = '*'
        reply(token)
    if method == "POST":
        receipt = json.loads((root / "receipt.json").read_text())
        assert receipt["status"] == "mint-dispatched"
        assert (root / "receipt.json").stat().st_mode & 0o777 == 0o600
        state["minted"] = True
        state["mint_body"] = body
        save()
        if mode == "unknown-mint":
            unknown()
        if mode == "existing-id":
            reply({"id": "b"*32, "value": "V"*40})
        reply({"id": "a"*32, "value": "bad" if mode == "bad-value" else "V"*40})
    if method == "DELETE":
        assert url.endswith("/" + "a"*32), "must never delete host writer"
        if mode != "revoke-visible":
            state["revoked"] = True
        save()
        if mode == "interrupted-list":
            os.kill(os.getppid(), signal.SIGTERM)  # second TERM cannot skip cleanup
        if mode == "unknown-revoke":
            unknown()
        reply({"id": "a"*32})
    raise AssertionError("unexpected API request")
if method == "DELETE":
    receipt = json.loads((root / "receipt.json").read_text())
    assert receipt["status"] == "delete-dispatched" and receipt["delete_pending"] is True
    assert receipt["deleted"] == state.get("delete_calls", 0)
    assert receipt["delete_dispatched"] == state.get("delete_calls", 0) + 1
    state["delete_calls"] = state.get("delete_calls", 0) + 1
    key = urllib.parse.unquote(urllib.parse.urlsplit(url).path.split("/", 2)[2])
    assert key in state["keys"], "must delete only prelisted exact keys"
    state["keys"].remove(key)
    save()
    if mode == "partial-progress" and state["delete_calls"] == 2:
        unknown()
    if mode == "interrupted-delete" and state["delete_calls"] == 2:
        state["interrupted_curl_pid"] = os.getpid()
        save()
        os.kill(os.getppid(), signal.SIGTERM)
        time.sleep(60)
    if mode == "unknown-delete":
        unknown()
    if mode == "partial-delete":
        print("<Error><Message>secret-reflection-do-not-print</Message></Error>\n200", end="")
    else:
        print("\n204", end="")
    sys.exit(0)
assert method == "GET"
state["lists"] = state.get("lists", 0) + 1
save()
if mode == "list-denied":
    print("<Error><Message>secret-reflection-do-not-print</Message></Error>\n403", end="")
    sys.exit(0)
if mode == "interrupted-list":
    state["interrupted_curl_pid"] = os.getpid()
    save()
    os.kill(os.getppid(), signal.SIGTERM)
    time.sleep(60)
query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
assert query["encoding-type"] == ["url"] and query["max-keys"] == ["1000"]
cursor = query.get("continuation-token", [None])[0]
keys = state["keys"]
more = bool(keys) and cursor is None and mode not in ("one-page", "duplicate-key")
rows = keys[:1] if more else keys[1:] if cursor else keys
if mode == "not-empty" and not keys:
    rows = ["raced-object"]
if mode == "duplicate-key":
    rows = ["duplicate", "duplicate"]
fields = '<Name>c0test-gw-backups</Name><Prefix/><MaxKeys>1000</MaxKeys><EncodingType>url</EncodingType>'
fields += '<KeyCount>%d</KeyCount><IsTruncated>%s</IsTruncated>' % (len(rows), str(more).lower())
if cursor:
    assert cursor == 'opaque+/=&?'
    fields += '<ContinuationToken>' + escape(cursor) + '</ContinuationToken>'
if more:
    fields += '<NextContinuationToken>opaque+/=&amp;?</NextContinuationToken>'
fields += ''.join('<Contents><Key>' + escape(urllib.parse.quote(key, safe='')) + '</Key><Size>7</Size></Contents>' for key in rows)
if mode == "wrong-bucket":
    fields = fields.replace('c0test-gw-backups', 'other-bucket')
if mode == "no-progress":
    fields = '<Name>c0test-gw-backups</Name><Prefix/><MaxKeys>1000</MaxKeys><EncodingType>url</EncodingType><KeyCount>0</KeyCount><IsTruncated>true</IsTruncated><NextContinuationToken>x</NextContinuationToken>'
if mode == "invalid-xml":
    fields = '<broken>'
if mode == "invalid-second-page" and cursor:
    fields = '<broken>'
if mode == "nested-error":
    fields = fields.replace('<Size>7</Size>', '<Size>7</Size><Error/>')
if mode == "bad-key-encoding":
    fields = fields.replace('%', '%XZ', 1)
xml = '<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">' + fields + '</ListBucketResult>'
if mode == "dtd":
    xml = '<!DOCTYPE x [<!ENTITY p "payload">]>' + xml
print(xml + "\n200", end="")
'''


class PurgeTest(unittest.TestCase):
    def setUp(self):
        self.sigterm_handler = signal.getsignal(signal.SIGTERM)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.root.chmod(0o700)
        self.receipt = self.root / "receipt.json"
        self.curl = self.root / "curl"
        self.curl.write_text(FAKE.replace("EXPECTED_R2_HOST", repr(R2_HOST)))
        self.curl.chmod(0o700)
        self.initial_keys = ["archive/one &?#%+☃.age", "../two//backup.age"]
        self.state()
        for mocked in (
                patch.dict(os.environ, {"PURGE_TEST_STATE": str(self.root), "SUDO_USER": "", "SUDO_UID": ""}),
                patch.object(mt.os, "geteuid", return_value=0),
                patch.object(mt, "purge_receipt_path", return_value=self.receipt),
                patch.object(mt.Api, "_tmp_root", return_value=str(self.root)),
                patch.object(mt, "minter_from_openbao", return_value=MINTER),
                patch.object(mt, "master_from_openbao", side_effect=AssertionError("master forbidden")),
                patch.object(mt, "BACKUP_ENV", "/must-not-read-or-write-host-secret")):
            mocked.start()
            self.addCleanup(mocked.stop)

    def state(self, mode="", keys=None):
        (self.root / "state").write_text(json.dumps({"mode": mode, "keys": self.initial_keys if keys is None else keys}))

    def run_main(self, args=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                mt.main(args or ["c0test-backups-purge"], curl=str(self.curl), now=NOW)
                code = 0
            except SystemExit as error:
                code = error.code
        for secret in (MINTER, VALUE, "secret-reflection-do-not-print"):
            self.assertNotIn(secret, out.getvalue() + err.getvalue())
            if self.receipt.exists():
                self.assertNotIn(secret, self.receipt.read_text())
        return code, out.getvalue(), err.getvalue()

    def calls(self):
        path = self.root / "calls"
        return [json.loads(row) for row in path.read_text().splitlines()] if path.exists() else []

    def test_fixed_scope_pagination_encoded_keys_and_verified_cleanup(self):
        code, out, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"c0test_backups_purge": "verified", "deleted": 2, "empty": True, "token_revoked": True})
        record = json.loads(self.receipt.read_text())
        self.assertEqual(record["status"], "verified")
        self.assertEqual((record["delete_dispatched"], record["deleted"], record["delete_pending"]),
                         (2, 2, False))
        self.assertTrue(record["authority_verified"])
        self.assertEqual(stat.S_IMODE(self.receipt.stat().st_mode), 0o600)
        calls = self.calls()
        minted = next(call["body"] for call in calls if call["method"] == "POST")
        self.assertEqual(minted, {
            "name": "c0test-gw-backups-purge", "expires_on": "2026-12-02T11:00:00Z",
            "condition": {"request_ip": {"in": ["194.195.127.214/32"]}},
            "policies": [{"effect": "allow", "resources": {"com.cloudflare.edge.r2.bucket.fdc03af65091401927c0557d895df743_default_c0test-gw-backups": "*"}, "permission_groups": [{"id": "item-write"}]}]})
        objects = [call for call in calls if is_r2(call["url"])]
        readback = next(i for i, call in enumerate(calls)
                        if call["method"] == "GET" and call["url"].endswith("/user/tokens/" + NEW_ID))
        self.assertLess(readback, calls.index(objects[0]))
        self.assertEqual([call["method"] for call in objects], ["GET", "GET", "DELETE", "DELETE", "GET"])
        self.assertTrue(objects[1]["url"].endswith("continuation-token=opaque%2B%2F%3D%26%3F"))
        self.assertTrue(objects[2]["url"].endswith("/archive%2Fone%20%26%3F%23%25%2B%E2%98%83.age"))
        self.assertTrue(objects[3]["url"].endswith("/..%2Ftwo%2F%2Fbackup.age"))
        self.assertTrue(all("--disable" in call["args"] for call in calls))
        self.assertTrue(all("--location" not in call["args"] and "--retry" not in call["args"] for call in calls))
        self.assertFalse(any(VALUE in str(call["args"]) or MINTER in str(call["args"]) for call in calls))
        self.assertEqual([c["url"] for c in calls if c["method"] == "DELETE" and "/user/tokens" in c["url"]], [mt.API + "/user/tokens/" + NEW_ID])
        self.assertEqual(calls[-1]["method"], "GET")

    def test_empty_bucket_still_revokes_and_verifies(self):
        self.state(keys=[])
        code, out, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["deleted"], 0)

    def test_documented_empty_and_multipage_token_inventories(self):
        for mode in ("tokens-empty", "tokens-multipage"):
            with self.subTest(mode=mode):
                self.state(mode, keys=[])
                self.assertEqual(self.run_main()[0], 0)
                self.assertTrue(json.loads(self.receipt.read_text())["token_revoked"])
                self.receipt.unlink()
                (self.root / "calls").unlink()

    def test_actual_authority_mismatch_revokes_bound_new_id_before_s3(self):
        for mode in ("policy-wrong-id", "policy-wrong-name", "policy-status", "policy-no-status",
                     "policy-not-before", "policy-expiry", "policy-no-expiry", "policy-naive-expiry",
                     "policy-ip", "policy-extra-ip", "policy-no-condition", "policy-resource",
                     "policy-account", "policy-permission", "policy-permission-name",
                     "policy-extra-permission", "policy-extra-policy", "policy-effect", "policy-extra-field"):
            with self.subTest(mode=mode):
                self.state(mode)
                self.assertEqual(self.run_main()[0], 4)
                calls = self.calls()
                self.assertFalse(any(is_r2(c["url"]) for c in calls))
                self.assertEqual([c["url"] for c in calls if c["method"] == "DELETE"],
                                 [mt.API + "/user/tokens/" + NEW_ID])
                record = json.loads(self.receipt.read_text())
                self.assertTrue(record["token_revoked"])
                self.assertNotIn("authority_verified", record)
                self.receipt.unlink()
                (self.root / "calls").unlink()

    def test_partial_and_interrupted_deletes_preserve_durable_uncertainty(self):
        for mode in ("partial-progress", "interrupted-delete"):
            with self.subTest(mode=mode):
                self.state(mode)
                self.assertEqual(self.run_main()[0], 4)
                record = json.loads(self.receipt.read_text())
                self.assertEqual((record["deleted"], record["delete_dispatched"], record["delete_pending"]),
                                 (1, 2, True))
                self.assertEqual(record["work_status"], "delete-dispatched")
                self.assertFalse(record["empty"])
                self.assertTrue(record["token_revoked"])
                for key in self.initial_keys:
                    self.assertNotIn(key, self.receipt.read_text())
                state = json.loads((self.root / "state").read_text())
                if mode == "interrupted-delete":
                    self.assertFalse(Path('/proc/%d' % state["interrupted_curl_pid"]).exists())
                self.assertFalse(list(self.root.glob('mint-token-*')))
                count = len(self.calls())
                self.assertEqual(self.run_main()[0], 4)
                self.assertEqual(count, len(self.calls()))
                self.receipt.unlink()
                (self.root / "calls").unlink()

    def test_work_deadline_stops_new_delete_and_still_revokes(self):
        original = mt.PurgeBudget.request_deadline
        def bounded(budget):
            if (not budget.cleanup and self.receipt.exists()
                    and json.loads(self.receipt.read_text())["deleted"] == 1):
                raise ValueError("fixture work deadline")
            return original(budget)
        with patch.object(mt.PurgeBudget, "request_deadline", bounded):
            self.assertEqual(self.run_main()[0], 4)
        record = json.loads(self.receipt.read_text())
        self.assertEqual((record["deleted"], record["delete_dispatched"], record["delete_pending"]),
                         (1, 1, False))
        self.assertTrue(record["token_revoked"])
        self.assertFalse(record["empty"])

    def test_budget_reserves_request_time_and_bounds_cleanup(self):
        with patch.object(mt.time, "monotonic", return_value=100):
            budget = mt.PurgeBudget()
            self.assertEqual(budget.deadline, 700)
            self.assertEqual(budget.request_deadline(), 170)
        with patch.object(mt.time, "monotonic", return_value=631):
            with self.assertRaises(ValueError):
                budget.request_deadline()
            budget.begin_cleanup()
            self.assertEqual(budget.deadline, 811)
            self.assertEqual(budget.request_deadline(), 701)
        with patch.object(mt.time, "monotonic", return_value=800):
            self.assertEqual(budget.request_deadline(), 811)
        with patch.object(mt.time, "monotonic", return_value=811):
            with self.assertRaises(ValueError):
                budget.request_deadline()

    def test_work_deadline_before_mint_dispatch(self):
        original = mt.PurgeBudget.request_deadline
        def bounded(budget):
            if self.calls() and self.calls()[-1]["url"].endswith('/permission_groups'):
                raise ValueError("fixture work deadline before mint")
            return original(budget)
        with patch.object(mt.PurgeBudget, "request_deadline", bounded):
            self.assertEqual(self.run_main()[0], 4)
        self.assertEqual(json.loads(self.receipt.read_text())["status"], "reserved")
        self.assertFalse(any(c["method"] in ("POST", "DELETE") for c in self.calls()))

    def test_no_options_root_and_sudo_gate_before_secret_read(self):
        for args in (["--master", "stdin", "c0test-backups-purge"],
                     ["--master", "openbao", "c0test-backups-purge"],
                     ["--job-approval", "c0test-backups-purge"],
                     ["c0test-backups-purge", "--bucket", "other"]):
            with self.subTest(args=args):
                self.assertNotEqual(self.run_main(args)[0], 0)
        for env in ({"SUDO_USER": "operator"}, {"SUDO_UID": "1000"}):
            with patch.dict(os.environ, env):
                self.assertEqual(self.run_main()[0], 1)
        with patch.object(mt.os, "geteuid", return_value=1000):
            self.assertEqual(self.run_main()[0], 1)
        self.assertFalse(self.calls())
        mt.minter_from_openbao.assert_not_called()

    def test_collision_or_unknown_inventory_never_mints(self):
        for mode in ("collision", "collision-page-two", "tokens-no-progress",
                     "tokens-wrong-count", "tokens-short-page", "tokens-wrong-page",
                     "tokens-wrong-per-page", "tokens-bool-total", "tokens-missing-total",
                     "tokens-wrong-total-pages", "tokens-total-changed", "tokens-duplicate-page"):
            with self.subTest(mode=mode):
                self.state(mode)
                self.assertEqual(self.run_main()[0], 4)
                self.assertFalse(any(c["method"] in ("POST", "DELETE") for c in self.calls()))
                self.receipt.unlink()  # fixture reset ONLY, never production behavior
                (self.root / "calls").unlink()

    def test_unknown_mint_keeps_reservation_and_never_retries_or_revokes(self):
        self.state("unknown-mint")
        self.assertEqual(self.run_main()[0], 4)
        self.assertEqual(json.loads(self.receipt.read_text())["status"], "mint-dispatched")
        count = len(self.calls())
        self.assertEqual(self.run_main()[0], 4)
        self.assertEqual(len(self.calls()), count)
        self.assertFalse(any(c["method"] == "DELETE" for c in self.calls()))

    def test_id_collision_never_revokes_existing_writer(self):
        self.state("existing-id")
        self.assertEqual(self.run_main()[0], 4)
        self.assertFalse(any(c["method"] == "DELETE" for c in self.calls()))

    def test_all_known_created_failures_revoke_only_new_id(self):
        for mode in ("bad-value", "list-denied", "wrong-bucket", "no-progress", "invalid-xml", "dtd",
                     "bad-key-encoding", "duplicate-key", "invalid-second-page", "nested-error",
                     "interrupted-list", "unknown-delete", "partial-delete", "not-empty"):
            with self.subTest(mode=mode):
                self.state(mode)
                self.assertEqual(self.run_main()[0], 4)
                calls = self.calls()
                revokes = [c for c in calls if c["method"] == "DELETE" and "/user/tokens/" in c["url"]]
                self.assertEqual([c["url"] for c in revokes], [mt.API + "/user/tokens/" + NEW_ID])
                if mode not in ("unknown-delete", "partial-delete", "not-empty"):
                    self.assertFalse(any(c["method"] == "DELETE" and is_r2(c["url"]) for c in calls))
                record = json.loads(self.receipt.read_text())
                self.assertTrue(record["token_revoked"])
                if mode == "interrupted-list":
                    state = json.loads((self.root / "state").read_text())
                    self.assertFalse(Path('/proc/%d' % state["interrupted_curl_pid"]).exists())
                    self.assertFalse(list(self.root.glob('mint-token-*')))
                self.assertEqual(signal.getsignal(signal.SIGTERM), self.sigterm_handler)
                self.receipt.unlink()
                (self.root / "calls").unlink()

    def test_unknown_or_visible_revoke_never_claims_success_or_retries(self):
        for mode in ("unknown-revoke", "revoke-visible", "revoke-truncated-inventory"):
            with self.subTest(mode=mode):
                self.state(mode)
                code, out, _ = self.run_main()
                self.assertEqual(code, 4)
                self.assertEqual(out, "")
                self.assertFalse(json.loads(self.receipt.read_text())["token_revoked"])
                count = len(self.calls())
                self.assertEqual(self.run_main()[0], 4)
                self.assertEqual(len(self.calls()), count)
                self.receipt.unlink()
                (self.root / "calls").unlink()

    def test_bound_response_and_transport_failures(self):
        tool = self.root / "output"
        tool.write_text("#!/usr/bin/env python3\nimport sys\nsys.stdout.write('x'*100)\n")
        tool.chmod(0o700)
        with self.assertRaises(ValueError):
            mt.purge_run([str(tool)], limit=16)
        tool.write_text("#!/usr/bin/env python3\nraise SystemExit(28)\n")
        with self.assertRaises(ValueError):
            mt.purge_run([str(tool)])

    def test_transport_deadline_reaps_curl_and_expired_budget_never_spawns(self):
        tool = self.root / "sleeping-curl"
        tool.write_text("#!/usr/bin/env python3\nimport os, time\nfrom pathlib import Path\n"
                        "(Path(os.environ['PURGE_TEST_STATE']) / 'child.pid').write_text(str(os.getpid()))\n"
                        "time.sleep(60)\n")
        tool.chmod(0o700)
        with self.assertRaises(ValueError):
            mt.purge_run([str(tool)], deadline=mt.time.monotonic() + 1)
        pid = int((self.root / 'child.pid').read_text())
        self.assertFalse(Path('/proc/%d' % pid).exists())
        with patch.object(mt.subprocess, "Popen") as spawn:
            with self.assertRaises(ValueError):
                mt.purge_run([str(tool)], deadline=mt.time.monotonic() - 1)
            spawn.assert_not_called()

    def test_failed_durable_reservation_never_dispatches_mint(self):
        with patch.object(mt.os, "fsync", side_effect=OSError("fixture fsync failure")):
            self.assertEqual(self.run_main()[0], 4)
        self.assertTrue(self.receipt.exists())
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.run_main()[0], 4)
        self.assertEqual(self.calls(), [])

    def test_unsafe_receipt_directory_refuses_before_provider_io(self):
        # Call the real trust check, not the injected integration directory.
        # A symlink for the immediate directory must never be followed.
        link = self.root / "link"
        link.symlink_to(self.root, target_is_directory=True)
        real = self.real_receipt_path
        with patch.object(mt, "C0TEST_PURGE_RECEIPT", str(link / "receipt.json")):
            with self.assertRaises(ValueError):
                real()

    real_receipt_path = staticmethod(mt.purge_receipt_path)


if __name__ == "__main__":
    unittest.main()
