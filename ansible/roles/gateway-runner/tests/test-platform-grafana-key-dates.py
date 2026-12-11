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
                rules=[rule("near", m.NAMES[0], "high"), rule("past", m.NAMES[1], "critical"),
                       rule("wazuh", "Wazuh critical event", "critical"),
                       rule("gateway", "Gateway silent", "critical")])


class Fake:
    def __init__(self):
        self.group = fixture()
        self.writes = []
        self.gets = 0
        self.fail = None
        self.mutate = None

    def __call__(self, path=m.GROUP, body=None):
        if body is None:
            self.gets += 1
            if self.mutate:
                self.mutate(self)
            return copy.deepcopy(self.group)
        self.writes.append((path, copy.deepcopy(body)))
        if self.fail == "before":
            raise OSError("private transport detail")
        uid = path.rsplit("/", 1)[-1]
        for index, rule in enumerate(self.group["rules"]):
            if rule["uid"] == uid:
                self.group["rules"][index] = copy.deepcopy(body)
        if self.fail == "after":
            raise OSError("lost successful response")
        if self.fail == "second" and len(self.writes) == 2:
            raise OSError("partial completion")
        if self.fail == "response":
            return {"message": "invalid response"}
        if self.fail == "readback":
            self.group["rules"][2]["labels"]["severity"] = "warning"
        return copy.deepcopy(body)


class Repair(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = self.temp.name + "/receipt.json"
        # Only filesystem trust is substituted. Actual receipt fsync/rename runs.
        self.trust = patch.object(m, "trusted", side_effect=lambda p, **kw: Path(p).stat())
        self.trust.start()
        self.addCleanup(self.trust.stop)
        self.api = Fake()

    def run_repair(self, **kw):
        return m.repair(self.api, self.path, SHA, **kw)

    def test_only_two_labels_full_fields_other_critical_rules_and_idempotency(self):
        before = copy.deepcopy(self.api.group)
        self.assertEqual(self.run_repair(), 0)
        self.assertEqual(self.api.group, m.expected(before))
        self.assertEqual(len(self.api.writes), 2)
        for path, body in self.api.writes:
            old = next(r for r in before["rules"] if r["uid"] == body["uid"])
            want = copy.deepcopy(old)
            want["labels"]["severity"] = "warning"
            self.assertEqual(body, want)
            self.assertTrue(path.startswith("/api/v1/provisioning/alert-rules/"))
        self.assertEqual(self.run_repair(), 0)
        self.assertEqual(self.run_repair(reconcile=True), 0)
        self.assertEqual(len(self.api.writes), 2)

    def test_already_warning_writes_nothing(self):
        self.api.group = m.expected(self.api.group)
        self.assertEqual(self.run_repair(), 0)
        self.assertEqual(self.api.writes, [])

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
        for failure in ("before", "after", "second", "response", "readback"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as folder:
                self.path = folder + "/receipt.json"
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

    def test_source_mismatch_and_reconcile_without_receipt(self):
        with self.assertRaisesRegex(m.Refused, "no retained"):
            self.run_repair(reconcile=True)
        self.run_repair()
        with self.assertRaisesRegex(m.Refused, "source differs"):
            m.repair(self.api, self.path, "e" * 40)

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
            calls.append((method, path, headers))
            if method == "PUT":
                result = fake(path, json.loads(body))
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
            getresponse=lambda: types.SimpleNamespace(status=200, read=lambda n: response["data"]), close=lambda: None)

    def test_fixed_host_no_redirect_proxy_or_group_write(self):
        calls = []
        connection = self.connection(Fake(), calls)
        with patch.object(m.http.client, "HTTPSConnection", return_value=connection) as connect:
            result = m.API("test")(m.GROUP)
            self.assertEqual(result["rules"][:2], fixture()["rules"][:2])
            self.assertEqual(len(calls), 3)
            self.assertEqual(connect.call_count, 3)
            connect.assert_called_with("arcforgelabs.grafana.net", timeout=30)
            for path, body in (("https://evil.invalid", None), (m.GROUP, {}), ("/api/v1/provisioning/alert-rules/../x", {})):
                with self.assertRaises(m.Refused):
                    m.API("test")(path, body)

    def test_official_group_get_and_individual_put_provenance_complete_both_rules(self):
        fake, calls = Fake(), []
        connection = self.connection(fake, calls)
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(m.http.client, "HTTPSConnection", return_value=connection), \
                patch.object(m, "trusted", side_effect=lambda p, **kw: Path(p).stat()):
            path = folder + "/receipt.json"
            api = m.API("test")
            self.assertEqual(m.repair(api, path, SHA), 0)
            self.assertEqual(len(fake.writes), 2)
            self.assertEqual(fake.group, m.expected(fixture()))
            self.assertEqual(m.repair(api, path, SHA, reconcile=True), 0)
            self.assertEqual(len(fake.writes), 2)
            self.assertTrue(all("X-Disable-Provenance" not in headers for _, _, headers in calls))

    def test_unknown_provenance_and_individual_mismatch_refuse_before_writes(self):
        for provenance, mismatch in (("", False), ("file", False), ("other", False), ("api", True)):
            fake, calls = Fake(), []
            connection = self.connection(fake, calls, provenance, mismatch)
            with self.subTest(provenance=provenance, mismatch=mismatch), \
                    patch.object(m.http.client, "HTTPSConnection", return_value=connection):
                with self.assertRaisesRegex(m.Refused, "individual key-date rule"):
                    m.API("test")()
                self.assertEqual(fake.writes, [])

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
                patch.object(m, "repair", side_effect=lambda *a: events.append("repair") or 0):
            self.assertEqual(m.run(None, "unused", "unused", ["grafana-key-dates", SHA]), 0)
            self.assertEqual(events, [parent + "/latch", parent, "repair"])
            events.clear()
            self.assertEqual(m.run(None, "unused", "unused", ["grafana-key-dates", SHA]), 0)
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
            module = types.SimpleNamespace(WORK=folder, check_source=lambda *a: events.append("source-bytes"),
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
                    patch.object(ra.os, "geteuid", return_value=0), patch.object(ra.os, "close"):
                self.assertEqual(ra.key_dates_dispatch(["grafana-key-dates", SHA]), 0)
                self.assertLess(events.index("source-bytes"), events.index("hardware"))
                self.assertLess(events.index("hardware"), events.index("effect"))
                self.assertEqual(events[:2], [("lock", "grafana", False), ("lock", "gateway-role", True)])
                events.clear()
                rs.require_owner_go = lambda *a: (_ for _ in ()).throw(ValueError("denied"))
                self.assertEqual(ra.key_dates_dispatch(["grafana-key-dates", SHA]), 1)
                self.assertNotIn("effect", events)
                events.clear()
                self.assertEqual(ra.key_dates_dispatch(["grafana-key-dates-reconcile", SHA]), 0)
                self.assertNotIn("hardware", events)
                self.assertNotIn("floor", events)
                events.clear()
                direct = types.SimpleNamespace(mode="grafana-key-dates", sha=SHA,
                    qualify=lambda *a: events.append("journal"),
                    authorize=lambda *a: events.append(("direct", a)))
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
                (Path(folder) / "receipt.json").touch()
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
                client.request(wire, {"machine_identity": "prod-gw-c235hc-01"})
            for invalid in (wire + " --force", wire.replace(SHA, "main"), wire.replace(SHA, SHA[:7]), wire + " /tmp/key"):
                with self.assertRaises(ValueError):
                    forced.commands(invalid)


if __name__ == "__main__":
    unittest.main()
