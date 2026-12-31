#!/usr/bin/env python3
"""Offline fixed repair boundary proof. No credentials, hardware or provider."""
import copy
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch, mock_open

ROOT = Path(__file__).resolve().parents[4]
FILES = ROOT / "ansible/roles/gateway-runner/files"


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


ROBOFORGE_HOST = load(
    "operator_host", Path(__file__).with_name("fixtures") / "operator-host.py"
).roboforge_host()


m = load("dates", FILES / "platform-grafana-key-dates")
ra = load("apply", FILES / "platform-reviewed-apply")
forced = load("forced", FILES / "platform-operator-command")
claim = load("claim", FILES / "platform-go-claim")
client = load("client", ROOT / "scripts/gateway/operator-client.py")
SHA = "d" * 40


def fixture():
    def rule(uid, title, severity):
        result = dict(uid=uid, title=title, folderUID="arcforge-security", ruleGroup="security", orgID=1,
                    labels=dict(severity=severity, **{"class": "security"}), condition="C", data=[{"model": {"expr": "keep"}}],
                    annotations={"triage": "live annotation, not the unshipped Wazuh edit"}, for_="5m",
                    noDataState="OK", execErrState="Error", isPaused=False, provenance="api", updated="old",
                    notification_settings=None, keep_firing_for="0s", unknown={"keep": True})
        result["for"] = result.pop("for_")
        return result
    return dict(title="security", folderUid="arcforge-security", interval=60,
                rules=[rule("near", m.NAMES[0], "warning"), rule("past", m.NAMES[1], "warning"),
                       rule("wazuh", "Wazuh critical event", "critical"),
                       rule("gateway", "Gateway silent", "critical")])


def warning_receipt(folder):
    path = str(Path(folder) / "receipt.json")
    m.save(path, {"source": "a" * 40, "phase": "verified", "after": fixture()})
    return path


class Fake:
    def __init__(self):
        self.group = fixture()
        self.writes = []
        self.probes = []
        self.gets = 0
        self.fail = None
        self.mutate = None
        self.extra_spec = {}

    def __call__(self):
        self.gets += 1
        if self.mutate:
            self.mutate(self)
        return copy.deepcopy(self.group)

    def expiry_rule(self, uid):
        rule = next(r for r in self.group["rules"] if r["uid"] == uid)
        return {"apiVersion": m.API_VERSION, "kind": "AlertRule",
                "metadata": {"name": uid, "namespace": m.NAMESPACE,
                             "resourceVersion": "7", "annotations": {"grafana.app/folder": "arcforge-security"}},
                "spec": {"title": rule["title"], "labels": copy.deepcopy(rule["labels"]),
                         "annotations": copy.deepcopy(rule["annotations"]), **self.extra_spec}}

    def require_version_guard(self, uid, version, *, recovery=False):
        self.probes.append((uid, version))
        if self.fail == "unguarded":
            raise m.Refused("Grafana did not demonstrate resource-version enforcement")
        if self.fail == "lost-probe":
            raise OSError("lost metadata probe response")

    def patch_expiry(self, uid, version):
        self.writes.append((uid, version))
        if self.fail == "before":
            raise OSError("private transport detail")
        if self.fail == "conflict":
            self.group["rules"][1]["annotations"]["triage"] = "concurrent edit"
            raise m.Refused("version changed")
        next(r for r in self.group["rules"] if r["uid"] == uid)["labels"]["severity"] = m.EXPIRY_SEVERITY
        if self.fail == "after":
            raise OSError("lost successful response")
        if self.fail == "response":
            return {"message": "invalid response"}
        if self.fail == "readback":
            self.group["rules"][2]["labels"]["severity"] = "warning"
        return self.expiry_rule(uid)


class Repair(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = self.temp.name + "/" + m.EXPIRY_RECEIPT
        self.prior = warning_receipt(self.temp.name)
        # Only filesystem trust is substituted. Actual receipt fsync/rename runs.
        self.trust = patch.object(m, "trusted", side_effect=lambda p, **kw: Path(p).stat())
        self.trust.start()
        self.addCleanup(self.trust.stop)
        self.api = Fake()

    def run_repair(self, **kw):
        return m.repair(self.api, self.path, SHA, warning_receipt=self.prior, **kw)

    def test_only_overdue_label_changes_and_warning_receipt_is_preserved(self):
        wanted = copy.deepcopy(self.api.group)
        wanted["rules"][1]["labels"]["severity"] = m.EXPIRY_SEVERITY
        previous = Path(self.prior).read_bytes()
        self.assertEqual(self.run_repair(), 0)
        self.assertEqual(self.api.group, wanted)
        self.assertEqual(self.api.writes, [("past", "7")])
        self.assertEqual(self.run_repair(), 0)
        self.assertEqual(self.run_repair(reconcile=True), 0)
        self.assertEqual(len(self.api.writes), 1)
        self.assertEqual(Path(self.prior).read_bytes(), previous)

    def test_unverified_predecessor_and_changed_query_refuse_before_any_write(self):
        prior = json.loads(Path(self.prior).read_text())
        Path(self.prior).write_text(json.dumps(prior | {"phase": "write-attempted"}))
        with self.assertRaisesRegex(m.Refused, "unverified"):
            self.run_repair()
        warning_receipt(self.temp.name)
        self.api.group["rules"][1]["data"][0]["model"]["expr"] = "changed"
        with self.assertRaisesRegex(m.Refused, "live rules differ"):
            self.run_repair()
        self.assertEqual(self.api.writes, [])
        self.assertFalse(Path(self.path).exists())

    def test_absent_duplicate_wrong_group_uid_and_rule_routing(self):
        for mutate in (lambda g: g["rules"].pop(0),
                       lambda g: g["rules"].append(dict(g["rules"][0], uid="another")),
                       lambda g: g.update(folderUid="wrong"),
                       lambda g: g["rules"][0].update(uid="../escape"),
                       lambda g: g["rules"][0].update(notification_settings={"receiver": "pager"})):
            with self.subTest(mutate=mutate):
                group = fixture()
                mutate(group)
                self.api.group = group
                with self.assertRaises(m.Refused):
                    self.run_repair()
                self.assertEqual(self.api.writes, [])
                self.assertFalse(Path(self.path).exists())

    def test_changed_unrelated_field_before_write_stops(self):
        def mutate(api):
            if api.gets == 2:
                api.group["rules"][2]["annotations"]["triage"] = "concurrent edit"
        self.api.mutate = mutate
        with self.assertRaisesRegex(m.Refused, "changed before write"):
            self.run_repair()
        self.assertEqual(self.api.writes, [])

    def test_errors_partial_write_and_lost_response_never_retry(self):
        for failure in ("before", "after", "response"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as folder:
                self.path = folder + "/" + m.EXPIRY_RECEIPT
                self.api = Fake()
                self.api.fail = failure
                with self.assertRaises((m.Refused, OSError, KeyError)):
                    self.run_repair()
                count = len(self.api.writes)
                self.api.fail = None
                for reconcile in (False, True):
                    try:
                        self.run_repair(reconcile=reconcile)
                    except m.Refused:
                        pass
                self.assertEqual(len(self.api.writes), count)
                self.assertEqual(json.loads(Path(self.path).read_text())["source"], SHA)

    def test_accepted_or_lost_probe_latches_and_allows_readback_only(self):
        for mode, error in (("unguarded", m.Refused), ("lost-probe", OSError)):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as folder:
                self.path = folder + "/" + m.EXPIRY_RECEIPT
                self.api = Fake()
                self.api.fail = mode
                with self.assertRaises(error):
                    self.run_repair()
                self.assertEqual(json.loads(Path(self.path).read_text())["phase"], "version-probe")
                self.assertEqual(self.run_repair(reconcile=True), 1)
                self.assertEqual(self.run_repair(), 1)
                self.assertEqual(self.api.probes, [("past", "7")])
                self.assertEqual(self.api.writes, [])

    def test_known_prewrite_probe_can_recover_once_with_a_new_source(self):
        with patch.object(m, "WORK", self.temp.name):
            self.api.fail = "unguarded"
            with self.assertRaises(m.Refused):
                m.repair(self.api, self.path, m.FIRST_PROBE_SOURCE, warning_receipt=self.prior)
            initial = Path(self.path).read_bytes()
            self.assertEqual(m.receipt_target(SHA, reconcile=True), (self.path, None))
            with self.assertRaisesRegex(m.Refused, "retained"):
                m.check_write_admission(m.FIRST_PROBE_SOURCE, direct=True)
            recovered, probe = m.receipt_target(SHA)
            self.assertEqual(Path(recovered).name, m.RECOVERY_RECEIPT)
            with self.assertRaisesRegex(m.Refused, "direct Staff Keycloak"):
                m.check_write_admission(SHA, direct=False)
            m.check_write_admission(SHA, direct=True)
            self.api.fail = None
            self.assertEqual(m.repair(self.api, recovered, SHA, warning_receipt=self.prior, first_probe=probe), 0)
            self.assertEqual(Path(self.path).read_bytes(), initial)
            self.assertEqual(json.loads(Path(recovered).read_text())["first_probe_source"], m.FIRST_PROBE_SOURCE)
            self.assertEqual(m.receipt_target(SHA, reconcile=True), (recovered, None))
            with self.assertRaisesRegex(m.Refused, "retained"):
                m.check_write_admission(SHA, direct=True)
            self.assertEqual(m.repair(self.api, recovered, SHA, True, warning_receipt=self.prior), 0)
            self.assertEqual(self.api.writes, [("past", "7")])

    def test_unknown_or_write_attempted_receipts_block_recovery(self):
        with patch.object(m, "WORK", self.temp.name):
            with self.assertRaisesRegex(m.Refused, "original #2295 version probe receipt"):
                m.check_write_admission(SHA, direct=True)
            for source, phase in ((SHA, "version-probe"), (m.FIRST_PROBE_SOURCE, "write-attempted"),
                                  (m.FIRST_PROBE_SOURCE, "verified")):
                with self.subTest(source=source, phase=phase):
                    m.save(self.path, {"source": source, "phase": phase})
                    with self.assertRaisesRegex(m.Refused, "retained"):
                        m.check_write_admission("c" * 40, direct=True)

    def test_matching_external_edit_does_not_rewrite_a_probe_receipt(self):
        self.api.fail = "unguarded"
        with self.assertRaises(m.Refused):
            self.run_repair()
        initial = Path(self.path).read_bytes()
        self.api.group["rules"][1]["labels"]["severity"] = m.EXPIRY_SEVERITY
        with self.assertRaisesRegex(m.Refused, "drifted after the version probe"):
            self.run_repair(reconcile=True)
        self.assertEqual(Path(self.path).read_bytes(), initial)
        self.assertEqual(self.api.writes, [])

    def test_changed_rule_and_a_second_probe_failure_block_recovery(self):
        with patch.object(m, "WORK", self.temp.name):
            self.api.fail = "unguarded"
            with self.assertRaises(m.Refused):
                m.repair(self.api, self.path, m.FIRST_PROBE_SOURCE, warning_receipt=self.prior)
            recovered, probe = m.receipt_target(SHA)
            self.api.extra_spec = {"keptModelField": "changed"}
            with self.assertRaisesRegex(m.Refused, "differ from the retained version probe"):
                m.repair(self.api, recovered, SHA, warning_receipt=self.prior, first_probe=probe)
            self.assertFalse(Path(recovered).exists())
            self.api.extra_spec = {}
            with self.assertRaisesRegex(m.Refused, "resource-version enforcement"):
                m.repair(self.api, recovered, SHA, warning_receipt=self.prior, first_probe=probe)
            with self.assertRaisesRegex(m.Refused, "retained"):
                m.check_write_admission("c" * 40, direct=True)
            self.assertEqual(self.api.writes, [])

    def test_version_conflict_leaves_the_other_edit_and_never_repeats_patch(self):
        self.api.fail = "conflict"
        with self.assertRaisesRegex(m.Refused, "version changed"):
            self.run_repair()
        self.assertEqual(self.api.group["rules"][1]["annotations"]["triage"], "concurrent edit")
        self.assertEqual(self.api.group["rules"][1]["labels"]["severity"], "warning")
        with self.assertRaisesRegex(m.Refused, "reconcile-only"):
            self.run_repair(reconcile=True)
        self.assertEqual(self.api.writes, [("past", "7")])

    def test_lost_response_with_other_group_drift_reports_verified_target(self):
        self.api.fail = "after"
        with self.assertRaises(OSError):
            self.run_repair()
        self.api.group["rules"][2]["labels"]["severity"] = "high"
        self.assertEqual(self.run_repair(reconcile=True), 1)
        self.assertEqual(json.loads(Path(self.path).read_text())["phase"], "verified-with-group-drift")
        self.assertEqual(self.api.writes, [("past", "7")])

    def test_lost_response_reconcile_checks_versioned_spec_too(self):
        self.api.fail = "after"
        with self.assertRaises(OSError):
            self.run_repair()
        self.api.extra_spec = {"futureField": "changed independently"}
        with self.assertRaisesRegex(m.Refused, "versioned expiry rule readback differs"):
            self.run_repair(reconcile=True)
        self.assertEqual(json.loads(Path(self.path).read_text())["phase"], "write-attempted")
        self.assertEqual(self.api.writes, [("past", "7")])

    def test_source_mismatch_and_reconcile_without_receipt(self):
        with self.assertRaisesRegex(m.Refused, "no retained"):
            self.run_repair(reconcile=True)
        self.run_repair()
        with self.assertRaisesRegex(m.Refused, "source differs"):
            m.repair(self.api, self.path, "e" * 40, warning_receipt=self.prior)

    def test_exact_reviewed_source_and_warning_contract(self):
        m.check_source(str(ROOT), str(FILES / "platform-reviewed-apply"))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / "ansible/roles/gateway-runner/files"
            target.mkdir(parents=True)
            for name in ("platform-reviewed-apply", "platform-grafana-key-dates"):
                (target / name).write_bytes((FILES / name).read_bytes())
            (root / "tofu/grafana").mkdir(parents=True)
            text = (ROOT / "tofu/grafana/secrets.tf").read_text()
            (root / "tofu/grafana/secrets.tf").write_text(text.replace('"warning"', '"critical"', 1))
            with self.assertRaisesRegex(m.Refused, "severity differs"):
                m.check_source(folder, str(FILES / "platform-reviewed-apply"))
            # Commented warnings must not conceal active critical definitions.
            comments = '\n'.join('# ' + line for line in text.splitlines())
            (root / "tofu/grafana/secrets.tf").write_text(comments + '\n' + text.replace('"warning"', '"critical"'))
            with self.assertRaisesRegex(m.Refused, "severity differs"):
                m.check_source(folder, str(FILES / "platform-reviewed-apply"))
            (target / "platform-reviewed-apply").write_text("changed")
            with self.assertRaisesRegex(m.Refused, "owner differs"):
                m.check_source(folder, str(FILES / "platform-reviewed-apply"))


class APIBoundary(unittest.TestCase):
    def connection(self, fake, calls, provenance="api", mismatch=False):
        response = {}
        def request(method, path, body=None, headers=None):
            payload = json.loads(body) if body is not None else None
            calls.append((method, path, headers, payload))
            response["status"] = 200
            if method == "PATCH":
                uid = path.rsplit("/", 1)[-1]
                actual_version = fake.expiry_rule(uid)["metadata"]["resourceVersion"]
                supplied_version = payload["metadata"]["resourceVersion"]
                if supplied_version != actual_version:
                    response["status"] = 409
                    result = {"kind": "Status", "reason": "Conflict", "message": (
                        'Operation cannot be fulfilled on alertrules.rules.alerting.grafana.app "past": '
                        "the object has been modified; please apply your changes to the latest version and try again"
                    )}
                elif "spec" in payload:
                    result = fake.patch_expiry(uid, supplied_version)
                else:
                    result = fake.expiry_rule(uid)
            elif path.startswith(m.VERSIONED_RULE):
                result = fake.expiry_rule(path.rsplit("/", 1)[-1])
            elif path == m.GROUP:
                result = fake()
                for row in result["rules"]:
                    row.pop("provenance", None)  # Official group GET distinction.
            else:
                result = copy.deepcopy(next(row for row in fake.group["rules"] if path == m.RULE + row["uid"]))
                result["provenance"] = provenance
                if mismatch:
                    result["annotations"]["triage"] = "concurrent edit"
            response["data"] = json.dumps(result).encode()
        return types.SimpleNamespace(request=request,
            getresponse=lambda: types.SimpleNamespace(status=response["status"], read=lambda n: response["data"]), close=lambda: None)

    def test_fixed_host_no_redirect_proxy_or_group_write(self):
        calls = []
        connection = self.connection(Fake(), calls)
        with patch.object(m.http.client, "HTTPSConnection", return_value=connection) as connect:
            result = m.API("test")()
            self.assertEqual(result["rules"][:2], fixture()["rules"][:2])
            self.assertEqual(len(calls), 3)
            self.assertEqual(connect.call_count, 3)
            connect.assert_called_with("arcforgelabs.grafana.net", timeout=30)
            for path, version in (("https://evil.invalid", None), (m.GROUP, "7"), (m.RULE + "../x", "7")):
                with self.assertRaises(m.Refused):
                    m.API("test").request(path, version=version)

    def test_official_group_get_and_individual_put_provenance_complete_both_rules(self):
        fake, calls = Fake(), []
        connection = self.connection(fake, calls)
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(m.http.client, "HTTPSConnection", return_value=connection), \
                patch.object(m, "trusted", side_effect=lambda p, **kw: Path(p).stat()):
            path = folder + "/" + m.EXPIRY_RECEIPT
            prior = warning_receipt(folder)
            api = m.API("test")
            self.assertEqual(m.repair(api, path, SHA, warning_receipt=prior), 0)
            self.assertEqual(len(fake.writes), 1)
            wanted = fixture()
            wanted["rules"][1]["labels"]["severity"] = m.EXPIRY_SEVERITY
            self.assertEqual(fake.group, wanted)
            self.assertEqual(m.repair(api, path, SHA, reconcile=True, warning_receipt=prior), 0)
            with self.assertRaises(m.Refused):
                api.patch_expiry("near", "7")
            with self.assertRaises(m.Refused):
                api.request(m.RULE + "past", version="7")
            effects = [(path, headers["Content-Type"], payload) for method, path, headers, payload in calls
                       if method != "GET"]
            self.assertEqual(effects, [
                (m.VERSIONED_RULE + "past", "application/merge-patch+json",
                 {"metadata": {"resourceVersion": "9223372036854775807"}}),
                (m.VERSIONED_RULE + "past", "application/merge-patch+json",
                 {"metadata": {"resourceVersion": "7"}, "spec": {"labels": {"severity": m.EXPIRY_SEVERITY}}}),
            ])
            self.assertEqual(len(fake.writes), 1)
            self.assertTrue(all("X-Disable-Provenance" not in headers for _, _, headers, _ in calls))

    def test_unknown_provenance_and_individual_mismatch_refuse_before_writes(self):
        for provenance, mismatch in (("", False), ("file", False), ("other", False), ("api", True)):
            fake, calls = Fake(), []
            connection = self.connection(fake, calls, provenance, mismatch)
            with self.subTest(provenance=provenance, mismatch=mismatch), \
                    patch.object(m.http.client, "HTTPSConnection", return_value=connection):
                with self.assertRaisesRegex(m.Refused, "individual key-date rule"):
                    m.API("test")()
                self.assertEqual(fake.writes, [])

    def test_versioned_identity_and_resource_version_are_required(self):
        fake = Fake()
        api = m.API("test")
        api.expiry_target = m.VERSIONED_RULE + "past"
        expected = fake.expiry_rule("past")
        with patch.object(api, "request", return_value=expected):
            self.assertEqual(api.expiry_rule("past")["metadata"]["resourceVersion"], "7")
            for key, value in (("resourceVersion", ""), ("namespace", "default"), ("name", "near")):
                with self.subTest(key=key):
                    wrong = copy.deepcopy(expected)
                    wrong["metadata"][key] = value
                    with patch.object(api, "request", return_value=wrong), self.assertRaises(m.Refused):
                        api.expiry_rule("past")

    def test_remote_version_one_uses_a_nonadjacent_probe_version(self):
        api = m.API("test")
        api.expiry_target = m.VERSIONED_RULE + "past"
        with patch.object(api, "request") as request:
            api.require_version_guard("past", "1")
        request.assert_called_once_with(api.expiry_target, version="9223372036854775807",
                                        observed_version="1", recovery_probe=False)

    def test_grafana_sql_conflict_is_bound_to_the_target_and_both_versions(self):
        api = m.API("test")
        api.expiry_target = m.VERSIONED_RULE + "fg2nds93p0268f"
        message = ('Operation cannot be fulfilled on alertrules.rules.alerting.grafana.app "fg2nds93p0268f": '
                   "version conflict while updating a record in the database with optimistic locking: "
                   "alert rule UID fg2nds93p0268f version 9223372036854775807 does not match 15")
        verified = {"kind": "Status", "reason": "Conflict", "code": 409, "status": "Failure",
                    "details": {"group": "rules.alerting.grafana.app", "kind": "alertrules", "name": "fg2nds93p0268f"},
                    "message": message}
        generic = {**verified, "message": (
            'Operation cannot be fulfilled on alertrules.rules.alerting.grafana.app "fg2nds93p0268f": '
            "the object has been modified; please apply your changes to the latest version and try again"
        )}
        for code, body, accepted in (
            (409, verified, True),
            (409, generic, False),
            (200, verified, False),
            (409, {**verified, "message": message.replace("does not match 15", "does not match 16")}, False),
            (409, {**verified, "message": message.replace("9223372036854775807", "9223372036854775806")}, False),
            (409, {**verified, "details": {**verified["details"], "name": "other"}}, False),
            (409, {**verified, "message": message.split(": ", 1)[0] + ": wrong provenance"}, False),
        ):
            calls = []
            connection = types.SimpleNamespace(request=lambda *a, **kw: calls.append((a, kw)), close=lambda: None,
                getresponse=lambda: types.SimpleNamespace(status=code, read=lambda n: json.dumps(body).encode()))
            with self.subTest(code=code, body=body), patch.object(m.http.client, "HTTPSConnection", return_value=connection):
                if accepted:
                    api.require_version_guard("fg2nds93p0268f", "15", recovery=True)
                else:
                    with self.assertRaisesRegex(m.Refused, "resource-version enforcement"):
                        api.require_version_guard("fg2nds93p0268f", "15", recovery=True)
                self.assertEqual(len(calls), 1)
                args, kwargs = calls[0]
                self.assertEqual(args, ("PATCH", api.expiry_target + "?dryRun=All"))
                self.assertEqual(json.loads(kwargs["body"]), {"metadata": {"resourceVersion": "9223372036854775807"}})

    def test_transport_refuses_unqualified_version_conflicts(self):
        api = m.API("test")
        api.expiry_target = m.VERSIONED_RULE + "past"
        for code, message in ((200, "The object has been modified"),
                              (409, "Managed by another owner; the object has been modified")):
            response = {"kind": "Status", "reason": "Conflict", "message": message}
            connection = types.SimpleNamespace(request=lambda *a, **kw: None,
                getresponse=lambda: types.SimpleNamespace(status=code, read=lambda n: json.dumps(response).encode()),
                close=lambda: None)
            with self.subTest(code=code), patch.object(m.http.client, "HTTPSConnection", return_value=connection):
                with self.assertRaisesRegex(m.Refused, "version enforcement"):
                    api.require_version_guard("past", "7")

    def test_response_errors(self):
        for status, data in ((302, b'{}'), (403, b'{}'), (500, b'{}'), (200, b'bad'),
                             (200, b'[]'), (200, b'{"x":1,"x":2}'), (200, b'{"x":NaN}')):
            connection = types.SimpleNamespace(request=lambda *a, **kw: None,
                getresponse=lambda: types.SimpleNamespace(status=status, read=lambda n: data), close=lambda: None)
            with self.subTest(status=status, data=data), patch.object(m.http.client, "HTTPSConnection", return_value=connection):
                with self.assertRaises(ValueError):
                    m.API("test")()


class Custody(unittest.TestCase):
    def test_first_use_directory_syncs_itself_and_parent_before_repair(self):
        events = []
        real_sync = m.os.fsync
        def sync(fd):
            events.append(m.os.readlink("/proc/self/fd/" + str(fd)))
            real_sync(fd)
        with tempfile.TemporaryDirectory() as parent, \
                patch.object(m, "WORK", parent + "/latch"), \
                patch.object(m, "trusted", side_effect=lambda p, **kw: Path(p).stat()), \
                patch.object(m.os, "fsync", side_effect=sync), \
                patch.object(m, "check_source"), patch.object(m, "credential", return_value="test"), \
                patch.object(m, "repair", side_effect=lambda *a, **kw: events.append("repair") or 0):
            self.assertEqual(m.run(None, "unused", "unused", ["grafana-key-dates-reconcile", SHA]), 0)
            self.assertEqual(events, [parent + "/latch", parent, "repair"])
            events.clear()
            self.assertEqual(m.run(None, "unused", "unused", ["grafana-key-dates-reconcile", SHA]), 0)
            self.assertEqual(events, [parent + "/latch", parent, "repair"])

    def test_switched_credentials_never_fall_back(self):
        rs = types.SimpleNamespace(TOOLS=str(ROOT / "ansible/roles/gateway-runner"), LIBEXEC="unused")
        with patch.object(m.os.path, "lexists", return_value=True), patch.object(m, "trusted") as trust, \
                patch("builtins.open", mock_open(read_data="ALLOWED='GRAFANA_AUTH'\n")):
            rs.load = lambda *a: types.SimpleNamespace(keys=lambda *args: {"GRAFANA_AUTH": "a" * 30})
            self.assertEqual(m.credential(rs), "a" * 30)
            trust.assert_not_called()
            rs.load = lambda *a: types.SimpleNamespace(keys=lambda *args: {})
            with self.assertRaises(m.Refused):
                m.credential(rs)
            trust.assert_not_called()

    def test_wrong_owner_writable_path_and_symlink_refused(self):
        for uid, mode in ((1000, 0o100600), (0, 0o100622), (0, 0o120600)):
            info = types.SimpleNamespace(st_uid=uid, st_mode=mode)
            with patch.object(m.os, "lstat", return_value=info), self.assertRaises(m.Refused):
                m.trusted("/fixed/key", private=True)


class Admission(unittest.TestCase):
    def test_dispatch_orders_source_lock_and_native_gate_before_effects(self):
        events = []
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "runner.json"
            config.write_text('{"repo":"arcforgelabs/platform"}')
            def lock(name, **kw):
                events.append(("lock", name, kw.get("shared", False)))
                return 123
            source = types.SimpleNamespace(snapshot=lambda sha: events.append("snapshot") or folder)
            module = types.SimpleNamespace(check_write_admission=m.check_write_admission,
                check_source=lambda *a: events.append("source-bytes"),
                run=lambda *a: events.append("effect") or 0)
            github = types.SimpleNamespace(github=None, installation_token=lambda *a: "private")
            rs = types.SimpleNamespace(CONFIG=str(config), LOCK_DIR=folder, ROLE_LOCK="gateway-role", LIBEXEC=folder,
                host_lock=lock, resolve=lambda *a, **kw: events.append(("main", kw)),
                not_older=lambda *a, **kw: events.append("floor"),
                ci_gate_passed=lambda *a: events.append(("ci", a)),
                require_owner_go=lambda *a: events.append("hardware"),
                load=lambda name, path: module if name == "key_dates_owner" else github)
            with patch.object(ra.importlib.machinery, "SourceFileLoader"), \
                    patch.object(ra.importlib.util, "spec_from_loader"), \
                    patch.object(ra.importlib.util, "module_from_spec", return_value=rs), \
                    patch.object(ra, "installed_provider_source", return_value=source), \
                    patch.object(ra.os, "geteuid", return_value=0), patch.object(ra.os, "close"), \
                    patch.object(m, "WORK", folder), \
                    patch.object(m, "trusted", side_effect=lambda p, **kw: Path(p).stat()):
                self.assertEqual(ra.key_dates_dispatch(["grafana-key-dates", SHA]), 1)
                self.assertIn("source-bytes", events)
                self.assertNotIn("hardware", events)
                self.assertNotIn("effect", events)
                self.assertEqual(events[:2], [("lock", "grafana", False), ("lock", "gateway-role", True)])
                events.clear()
                self.assertEqual(ra.key_dates_dispatch(["grafana-key-dates-reconcile", SHA]), 0)
                self.assertNotIn("hardware", events)
                self.assertNotIn("floor", events)
                events.clear()
                direct = types.SimpleNamespace(mode="grafana-key-dates", sha=SHA,
                    qualify=lambda *a: events.append("journal"),
                    authorize=lambda *a: events.append(("direct", a)))
                m.save(Path(folder) / m.EXPIRY_RECEIPT, {"source": m.FIRST_PROBE_SOURCE, "phase": "version-probe"})
                self.assertEqual(ra.key_dates_dispatch(["grafana-key-dates", SHA], direct=direct), 0)
                self.assertEqual(events[-5:], ["floor", ("ci", ("arcforgelabs/platform", SHA)), "journal",
                                              ("direct", ("prod-forge-gateway", SHA)), "effect"])
                self.assertNotIn("hardware", events)
                events.clear()
                with self.assertRaisesRegex(ValueError, "differs"):
                    ra.key_dates_dispatch(["grafana-key-dates-reconcile", SHA], direct=direct)
                self.assertEqual(events, [])
                direct.authorize = lambda *a: (_ for _ in ()).throw(ValueError("denied"))
                self.assertEqual(ra.key_dates_dispatch(["grafana-key-dates", SHA], direct=direct), 1)
                self.assertNotIn("effect", events)
                events.clear()
                (Path(folder) / m.RECOVERY_RECEIPT).touch()
                self.assertEqual(ra.key_dates_dispatch(["grafana-key-dates", SHA], direct=direct), 1)
                self.assertNotIn("journal", events)
                self.assertNotIn("effect", events)
                events.clear()
                direct.mode = "grafana-key-dates-reconcile"
                self.assertEqual(ra.key_dates_dispatch(["grafana-key-dates-reconcile", SHA], direct=direct), 0)
                self.assertNotIn("journal", events)
                self.assertNotIn("floor", events)

    def test_client_selector_owner_hardware_sudo_and_lanes(self):
        import jinja2
        import tomllib
        lanes = tomllib.loads((ROOT / "scripts/gateway/lanes.toml").read_text())["job"]
        for mode in ("grafana-key-dates", "grafana-key-dates-reconcile"):
            wire = "2117 " + mode + " " + SHA
            rows = forced.commands(wire)
            self.assertEqual(rows, [("/usr/local/sbin/platform-reviewed-apply", mode, SHA)])
            self.assertEqual(forced.needs_go(rows), mode == "grafana-key-dates")
            self.assertTrue(forced.owner_go(rows))
            self.assertEqual(lanes[forced.lane_key(rows)]["lane"], "yubikey" if mode == "grafana-key-dates" else "no-stop")
            with patch.object(claim, "FORCED_COMMAND", str(FILES / "platform-operator-command")):
                self.assertEqual(claim.owner_wire("platform-reviewed-apply", [mode, SHA]), wire)
            for account in ("arc-operator", "roboforge-operator", "aegis-operator"):
                self.assertEqual(forced.admitted(rows, account), account == "arc-operator")
                text = jinja2.Template((FILES.parent / "templates/openclaw-operator-sudoers.j2").read_text()).render(
                    platform_cert_operator={"account": account}, ansible_managed="fixture")
                self.assertEqual("^grafana-key-dates" in text, account == "arc-operator")
            with self.assertRaisesRegex(KeyError, "gateway_host"):
                client.request(wire, {"machine_identity": "prod-arc-haven"})
            with self.assertRaises(client.Refused):
                client.request(wire, {"machine_identity": ROBOFORGE_HOST})
            for invalid in (wire + " --force", wire.replace(SHA, "main"), wire.replace(SHA, SHA[:7]), wire + " /tmp/key"):
                with self.assertRaises(ValueError):
                    forced.commands(invalid)


if __name__ == "__main__":
    unittest.main()
