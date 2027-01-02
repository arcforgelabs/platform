#!/usr/bin/python3 -I
"""Main resolver/lock/dispatch contract; no provider effects."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

PATH = Path(__file__).resolve().parents[1] / "files/platform-console"
loader = importlib.machinery.SourceFileLoader("console_job", str(PATH))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)
ROOT = PATH.parents[4]


def historical_manifest(path, filename):
    """Reconstruct the historical input. The installed digest must still match exactly."""
    lines = path.read_bytes().splitlines(keepends=True)
    last = next(i for i, line in enumerate(lines) if line.endswith(b"  " + filename + b"\n"))
    path.write_bytes(b"".join(lines[:last + 1]))


class History(unittest.TestCase):
    def release_root(self):
        """Exercise the installed 0055 job on its exact historical release."""
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        folder = Path("ui/worker/migrations")
        manifest = root / folder / "SHA256SUMS"
        manifest.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / folder / "SHA256SUMS", manifest)
        historical_manifest(manifest, b"0055_support_files.sql")
        for line in manifest.read_text().splitlines():
            name = line.split("  ")[1]
            shutil.copyfile(ROOT / folder / name, root / folder / name)
        executor = Path("scripts/console/migrate.py")
        (root / executor).parent.mkdir(parents=True)
        shutil.copyfile(ROOT / executor, root / executor)
        return root

    def test_0055_rejects_later_unapproved_migrations(self):
        with self.assertRaisesRegex(m.Refused, "reviewed 0055"):
            m.history_manifest(ROOT)

    def test_0057_report_only(self):
        root = self.release_root()
        folder = Path("ui/worker/migrations")
        for file in ("SHA256SUMS", "0056_legal_acceptances.sql", "0057_wallet_views.sql"):
            shutil.copyfile(ROOT / folder / file, root / folder / file)
        historical_manifest(root / folder / "SHA256SUMS", b"0057_wallet_views.sql")
        self.assertEqual(m.history_manifest(root, report=True)[1][-1], "0057_wallet_views.sql")
        with self.assertRaisesRegex(m.Refused, "reviewed 0055"):
            m.history_manifest(root)

    def test_report_0056_keeps_migration_authority_at_0055(self):
        root = self.release_root()
        folder = Path("ui/worker/migrations")
        for file in ("SHA256SUMS", "0056_legal_acceptances.sql"):
            shutil.copyfile(ROOT / folder / file, root / folder / file)
        historical_manifest(root / folder / "SHA256SUMS", b"0056_legal_acceptances.sql")
        _, names = m.history_manifest(root, report=True)
        outputs = types.SimpleNamespace(stdout='order_database_id = "11111111-2222-4333-8444-555555555555"\n')
        with (patch.object(m.subprocess, "run", return_value=outputs),
              patch.object(m, "read_d1_history", return_value=names[:-1]) as read,
              patch.object(m, "run_migrations") as write,
              contextlib.redirect_stdout(io.StringIO()) as out):
            self.assertEqual(m.d1_history(root, {}), 0)
            self.assertEqual(json.loads(out.getvalue()), dict(
                verified=54, through="0055", pending=["0056"], complete=False))
            with self.assertRaisesRegex(m.Refused, "reviewed 0055"):
                m.checked_history(root, {})
            (root / folder / "0056_legal_acceptances.sql").write_bytes(b"changed")
            with self.assertRaisesRegex(m.Refused, "migration files differ"):
                m.d1_history(root, {})
            read.assert_called_once()
            write.assert_not_called()

    def test_0055_refuses_partial_history_and_checks_again_after_approval(self):
        root = self.release_root()
        _, names = m.history_manifest(root)
        role, sha = types.SimpleNamespace(PATH="/fixed"), "a"*40
        with (patch.object(m, "checked_history") as history, patch.object(m, "run_migrations", return_value=0) as run):
            direct = Mock()
            for count in (0, 41, 43, 53, 54):
                history.return_value = names, names[:count]
                with self.assertRaisesRegex(m.Refused, "0043"):
                    m.release_0055(role, root, [], direct, sha, None)
            direct.authorize.assert_not_called()
            start, end = (names, names[:42]), (names, names)
            history.side_effect = [start, end]
            with self.assertRaisesRegex(m.Refused, "during approval"):
                m.release_0055(role, root, [], direct, sha, None)
            run.assert_not_called()
            direct.reset_mock()
            history.side_effect = [start, start, end]
            self.assertEqual(m.release_0055(role, root, [], direct, sha, None), 0)
            direct.authorize.assert_called_once_with("arcforge-console-orders", sha)
            run.assert_called_once_with(role, root, [], "--support-only")
            direct.finish.assert_called_once_with(0)
            history.side_effect = [start, end]
            with self.assertRaisesRegex(m.Refused, "incomplete"):
                m.release_0055(role, root, [], direct, sha, "prior")
            self.assertEqual(m.release_0055(role, root, [], direct, sha, "prior"), 0)
            direct.finish_migration_reconciliation.assert_called_once_with("prior", 0)
            run.assert_called_once()


    def test_only_a_verified_prefix_is_reported(self):
        root = self.release_root()
        _, names = m.history_manifest(root)
        self.assertEqual((len(names), names[41][:4], names[-1][:4]), (54, "0043", "0055"))
        target = "11111111-2222-4333-8444-555555555555"
        outputs = types.SimpleNamespace(stdout=f'order_database_id = "{target}"\n')
        with (patch.object(m.subprocess, "run", return_value=outputs) as run,
              patch.object(m, "read_d1_history") as reader,
              patch.object(m, "run_migrations") as write):
            for count in (42, 45, 49, 50, 51, 52, 53, 54):
                reader.return_value = names[:count]
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(m.dispatch(types.SimpleNamespace(PATH="/fixed"),
                                                ["d1-history", "a"*40], root, [], None, "a"*40), 0)
                self.assertEqual(json.loads(out.getvalue()), dict(verified=count, through=names[count-1][:4],
                                 complete=count == len(names), pending=[n[:4] for n in names[count:]]))
                self.assertEqual(reader.call_args.args[1], target)
                self.assertEqual(run.call_args.args[0], [m.PLATFORM_TOFU, "list-outputs", "tofu/console"])
            for invalid in ([], names[1:], names + ["private"], names[:42] + [names[41]]):
                reader.return_value = invalid
                with self.assertRaises(m.Refused):
                    m.d1_history(root, {})
            write.assert_not_called()
            reader.reset_mock()
            outputs.stdout = ""
            with self.assertRaises(m.Refused):
                m.d1_history(root, {})
            reader.assert_not_called()

    def test_no_floating_source_or_caller_sql(self):
        with self.assertRaises(m.Refused):
            m.main(["d1-history", "main"])
        with self.assertRaises(SystemExit):
            m.main(["d1-history", "a"*40, "SELECT 1"])
        with tempfile.TemporaryDirectory() as tmp:
            for folder in ("scripts/console", "ui/worker/migrations"):
                shutil.copytree(ROOT / folder, Path(tmp) / folder)
            (Path(tmp) / "ui/worker/migrations/0050_member_activity.sql").write_text("SELECT 1")
            with patch.object(m.subprocess, "run") as run, self.assertRaises(m.Refused):
                m.d1_history(tmp, {})
            run.assert_not_called()

    def test_one_fixed_read_and_no_redirect(self):
        with (tempfile.TemporaryDirectory() as tmp, patch.object(m, "D1_PLAN", str(Path(tmp, "plan"))),
              patch.object(m.http.client, "HTTPSConnection") as connection):
            Path(m.D1_PLAN).write_text("CLOUDFLARE_API_TOKEN=" + "x"*32 + "\n")
            Path(m.D1_PLAN).chmod(0o600)
            client = connection.return_value
            response = client.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps({"success": True, "result": [
                {"success": True, "results": [{"name": "first"}]}]}).encode()
            info = types.SimpleNamespace(st_mode=0o100600, st_uid=0)
            with patch.object(m.os, "fstat", return_value=info):
                self.assertEqual(m.read_d1_history("acct", "db"), ["first"])
                connection.assert_called_once_with("api.cloudflare.com", timeout=30)
                method, path, body, _ = client.request.call_args.args
                self.assertEqual((method, path), ("POST", "/client/v4/accounts/acct/d1/database/db/query"))
                self.assertEqual(json.loads(body), {"sql": "SELECT name FROM d1_migrations ORDER BY id LIMIT 201"})
                rows = lambda n: json.dumps({"success": True, "result": [
                    {"success": True, "results": [{"name": f"{i:04}.sql"} for i in range(n)]}]}).encode()
                for count in (51, 200):
                    response.read.return_value = rows(count)
                    self.assertEqual(len(m.read_d1_history("acct", "db")), count)
                response.read.return_value = rows(201)
                with self.assertRaisesRegex(m.Refused, "longer than"):
                    m.read_d1_history("acct", "db")
                client.reset_mock()
                response.status = 307
                with self.assertRaises(m.Refused):
                    m.read_d1_history("acct", "db")
                self.assertEqual(client.request.call_count, 1)
                info.st_mode = 0o100644
                with self.assertRaises(m.Refused):
                    m.read_d1_history("acct", "db")
                self.assertEqual(client.request.call_count, 1)


class ReleaseStatus(unittest.TestCase):
    def test_local_gateway_binding_suffix(self):
        suffix = "_0123456789abcdef0123456789abcdef"
        kinds = {"ORIGIN": "vpc_service", "PUBLIC_HOST": "plain_text", "PILOT": "plain_text",
                 "REPORT_AUD": "plain_text", "REPORT_CLIENT_ID": "secret_text"}
        rows = [{"name": "SELF_HOSTED_" + key + suffix, "type": kind, "text": "private"}
                for key, kind in kinds.items()]

        def summary(items):
            return m.binding_summary("v", {"id": "v", "resources": {"bindings": items}})

        self.assertEqual(summary(rows)["bindings"],
                         {row["name"]: {"type": row["type"]} for row in rows})
        for name in ("OTHER" + suffix, "SELF_HOSTED_UNKNOWN" + suffix,
                     "SELF_HOSTED_ORIGIN" + suffix[:-1], "SELF_HOSTED_ORIGIN" + suffix + "a",
                     "SELF_HOSTED_ORIGIN" + suffix.replace("a", "g"), rows[0]["name"]):
            with self.subTest(name=name), self.assertRaises(m.Refused):
                summary(rows + [{"name": name, "type": "vpc_service"}])

    def test_fixed_read_only_version_and_redaction(self):
        version = "11111111-2222-4333-8444-555555555555"
        other = "22222222-2222-4333-8444-555555555555"
        deployment = {"id": version, "versions": [{"percentage": 75, "version_id": version},
                                                  {"percentage": 25, "version_id": other}]}
        previous = {"id": other, "versions": [{"percentage": 100, "version_id": other}]}
        listing = {"deployments": [deployment, previous]}
        details = {"id": version, "resources": {"bindings": [
            {"name": "CHECKOUT_DB", "type": "d1", "id": "hidden-database"},
            {"name": "BILLING_SHADOW", "type": "plain_text", "text": "hidden-customer"}]}}
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(m, "APPLIED_CONSOLE", str(Path(tmp, "console"))),
              patch.object(m, "console_plan_token", return_value="hidden-token"),
              patch.object(m, "history_manifest", return_value=("acct", [])),
              patch.object(m.http.client, "HTTPSConnection") as connection,
              patch.object(m, "run_migrations") as migrate):
            Path(m.APPLIED_CONSOLE).write_bytes(b"a"*40 + b"\n")
            client = connection.return_value
            response = client.getresponse.return_value
            response.status = 200
            old = {"id": other, "resources": {"bindings": [
                {"name": "CHECKOUT_DB", "type": "d1", "database_id": "hidden-database"}]}}
            response.read.side_effect = [json.dumps(dict(success=True, result=row)).encode()
                                         for row in (listing, details, old, listing)]
            info = types.SimpleNamespace(st_mode=0o100600, st_uid=0)
            with patch.object(m.os, "fstat", return_value=info), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(m.dispatch(None, ["release-status", "b"*40], ROOT, [], None, "b"*40), 0)
                with (patch.object(m, "worker_get", side_effect=[
                        listing, details, old, {"deployments": [previous]}]), self.assertRaises(m.Refused)):
                    m.release_status(ROOT)
                response.status = 302
                with self.assertRaises(m.Refused):
                    m.release_status(ROOT)
            self.assertNotIn("hidden", out.getvalue())
            result = json.loads(out.getvalue())
            self.assertEqual(result["apply_floor"], "a"*40)
            self.assertEqual(result["active"]["percentages"], {version: 75, other: 25})
            self.assertEqual(result["previous"]["percentages"], {other: 100})
            self.assertEqual(result["versions"][version]["bindings"]["CHECKOUT_DB"],
                             result["versions"][other]["bindings"]["CHECKOUT_DB"])
            self.assertTrue(result["versions"][other]["billing_pilot_absent"])
            self.assertFalse(result["versions"][version]["billing_pilot_absent"])
            self.assertEqual([call.args for call in client.request.call_args_list], [
                ("GET", "/client/v4/accounts/acct/workers/scripts/arcforge-console/" + path)
                for path in ("deployments", "versions/" + version, "versions/" + other,
                             "deployments", "deployments")])
            migrate.assert_not_called()

    def test_refuse_ambiguous_or_unpinned_input(self):
        with self.assertRaises(m.Refused):
            m.main(["release-status", "main"])
        with self.assertRaises(SystemExit):
            m.main(["release-status", "a"*40, "other"])
        ident = "11111111-2222-4333-8444-555555555555"
        for version, weight in ((ident, 99), ("../settings", 100), (ident, True)):
            with self.assertRaises(m.Refused):
                m.deployment_rows({"deployments": [{"id": ident, "versions": [
                    {"percentage": weight, "version_id": version}]}]})
        row = {"type": "plain_text", "name": "A"}
        conflict = {"type": "d1", "name": "D", "database_id": "db", "id": "different"}
        with self.assertRaises(m.Refused):
            m.binding_summary(ident, {"id": ident, "resources": {"bindings": [conflict]}})
        with self.assertRaises(m.Refused):
            m.binding_summary(ident, {"id": ident, "resources": {"bindings": [row, row]}})


class Job(unittest.TestCase):
    def test_pilot_handoff_checks_the_pairing_and_only_writes_ciphertext(self):
        pairing = "11111111-2222-4333-8444-555555555555"
        values = {"account": "cabc12", "id": pairing, "tunnel_token": "dummy-tunnel-token",
                  "report_id": "dummy-report-id", "report_secret": "dummy-report-secret"}
        outputs = {"self_hosted_pilot_credentials": {"value": values},
                   "unrelated_credential": {"value": "dummy-unrelated-secret"}}
        ciphertext = b"-----BEGIN AGE ENCRYPTED FILE-----" + b"\nsynthetic"
        state = types.SimpleNamespace(returncode=0, stdout=json.dumps(outputs).encode())
        encrypted = types.SimpleNamespace(returncode=0, stdout=ciphertext)
        with tempfile.TemporaryDirectory() as dest:
            recipients = Path(dest, "secrets/age-recipients")
            recipients.mkdir(parents=True)
            (recipients / "yubikey-keychain.txt").write_text("# test key\nage1yubikey1" + "a" * 32 + "\n")
            out = io.BytesIO()
            with patch.object(m, "provider_run", return_value=state), patch.object(
                    m.subprocess, "run", return_value=encrypted) as encrypt:
                self.assertEqual(m.pilot_handoff(dest, {"PATH": "/fixed/bin"}, pairing, out), 0)
                self.assertEqual(encrypt.call_args.args[0][0], "/opt/platform-tools/bin/age")
                self.assertEqual(encrypt.call_args.kwargs["env"]["PATH"], "/fixed/bin")
                self.assertEqual(json.loads(encrypt.call_args.kwargs["input"]), values)
                self.assertEqual(out.getvalue(), ciphertext)
                encrypt.reset_mock()
                with self.assertRaisesRegex(m.Refused, "does not match"):
                    m.pilot_handoff(dest, {"PATH": "/fixed/bin"}, "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", io.BytesIO())
                encrypt.assert_not_called()

    def test_pilot_handoff_refuses_release_only_source_before_reading_outputs(self):
        pairing = "11111111-2222-4333-8444-555555555555"
        sha = "a" * 40
        github = object()
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config.json"
            config.write_text(json.dumps({"repo": "arcforgelabs/platform"}))
            def resolve(read, repo, token, ref, *, trains=True):
                self.assertIs(read, github)
                self.assertEqual((repo, token, ref, trains), ("arcforgelabs/platform", "read", sha, False))
                raise ValueError("commit is not on main")
            rs = types.SimpleNamespace(
                CONFIG=str(config), LIBEXEC="/installed", ROLE_LOCK="gateway-role", TOOLS_LOCK="gateway-tools",
                host_lock=Mock(return_value=9), require_owner_go=Mock(),
                resolve=resolve, installed_source=Mock(),
                load=Mock(return_value=types.SimpleNamespace(github=github, installation_token=Mock(return_value="read"))),
            )
            loader = types.SimpleNamespace(name="test_owner", exec_module=lambda obj: obj.__dict__.update(rs.__dict__))
            spec = importlib.util.spec_from_loader("test_owner", loader=None)
            with (patch.object(m.os, "geteuid", return_value=0),
                  patch.object(m.importlib.machinery, "SourceFileLoader", return_value=loader),
                  patch.object(m.importlib.util, "spec_from_loader", return_value=spec)):
                with self.assertRaisesRegex(ValueError, "commit is not on main"):
                    m.main(["local-pilot-handoff", pairing, sha])
            rs.require_owner_go.assert_not_called()
            rs.installed_source.assert_not_called()

    def test_attended_archive_runs_only_the_installed_0027_job_after_approval(self):
        self.assert_attended_migration("archive-migrate", m.verify_archive_migrator, ["--archive-only"])

    def test_attended_console_runs_only_the_pinned_0041_job_after_approval(self):
        self.assert_attended_migration("console-d1-0041", m.verify_console_0041_migrator, ["--support-only"])

    def test_attended_reef_0043(self):
        self.assert_attended_migration("console-d1-0043", m.verify_console_0043_migrator, ["--reason-only"])

    def assert_attended_migration(self, operation, verifier, arguments):
        sha = "b" * 40
        github = object()
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config.json"
            config.write_text(json.dumps({"repo": "arcforgelabs/platform"}))
            source = Mock()
            source.selected.return_value = sha
            rs = types.SimpleNamespace(CONFIG=str(config), LIBEXEC="/installed", PATH="/fixed/bin",
                                       ROLE_LOCK="gateway-role", TOOLS_LOCK="gateway-tools", host_lock=Mock(return_value=9),
                                       require_owner_go=Mock(), installed_source=Mock(return_value=source),
                                       resolve=Mock(return_value=sha), ci_gate_passed=Mock())
            rs.load = Mock(return_value=types.SimpleNamespace(github=github, installation_token=Mock(return_value="read")))
            approval = Mock(mode=operation, sha=sha)
            trace = Mock()
            trace.attach_mock(source.checkout, "checkout")
            trace.attach_mock(approval, "approval")
            loader = types.SimpleNamespace(name="test_owner", exec_module=lambda obj: obj.__dict__.update(rs.__dict__))
            spec = importlib.util.spec_from_loader("test_owner", loader=None)
            temporary_directory = tempfile.TemporaryDirectory
            preflight_result = 4

            def run(cmd, **kwargs):
                if cmd[0] == "/usr/bin/systemctl":
                    return types.SimpleNamespace(stdout="", returncode=0)
                if cmd[-1] == ("--reason-status" if operation == "console-d1-0043" else "--support-status"):
                    self.assertEqual(kwargs["pass_fds"], [9, 9, 9])
                    trace.read_history()
                    return types.SimpleNamespace(returncode=preflight_result)
                script = "migrate-reef.py" if operation == "console-d1-0043" else "migrate.py"
                self.assertEqual(cmd, ["/usr/bin/python3", "-I", "scripts/console/" + script, *arguments])
                self.assertEqual(kwargs["pass_fds"], [9, 9, 9])
                trace.run_migration()
                return types.SimpleNamespace(returncode=0)

            with (patch.object(m.os, "geteuid", return_value=0),
                  patch.object(m.importlib.machinery, "SourceFileLoader", return_value=loader),
                  patch.object(m.importlib.util, "spec_from_loader", return_value=spec),
                  patch.object(m.tempfile, "TemporaryDirectory", side_effect=lambda **_: temporary_directory(dir=work)),
                  patch.object(m.subprocess, "run", side_effect=run),
                  patch.object(m, verifier.__name__, wraps=verifier) as verify):
                source.selected.return_value = "c" * 40
                with self.assertRaisesRegex(ValueError, "active installed source"):
                    m.main(["migrate", sha], direct=approval)
                approval.qualify.assert_not_called()
                source.selected.return_value = sha
                for mode in (operation, operation + "-reconcile"):
                    approval.mode = mode
                    verify.side_effect = ValueError("unexpected migrator")
                    with self.assertRaisesRegex(ValueError, "unexpected migrator"):
                        m.main(["migrate", sha], direct=approval)
                approval.authorize.assert_not_called()
                approval.finish_migration_reconciliation.assert_not_called()
                trace.run_migration.assert_not_called()
                approval.mode = operation
                verify.side_effect = None

                def checkout(_sha, dest):
                    for file in ("scripts/console/migrate.py", "ui/worker/migrations/SHA256SUMS",
                                 "ui/worker/migrations/0027_box_archives.sql", "scripts/console/migrate-reef.py"):
                        target = Path(dest, file)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(ROOT / file, target)
                        if operation == "console-d1-0041" and target.name == "SHA256SUMS":
                            historical_manifest(target, b"0041_support_request_channel.sql")
                        if operation == "console-d1-0043" and target.name == "SHA256SUMS":
                            historical_manifest(target, b"0043_reef_reason.sql")

                source.checkout.side_effect = checkout
                if operation in ("console-d1-0041", "console-d1-0043"):
                    preflight_result = 1
                    with self.assertRaisesRegex(ValueError, "before approval"):
                        m.main(["migrate", sha], direct=approval)
                    approval.authorize.assert_not_called()
                    preflight_result = 4
                approval.authorize.side_effect = ValueError("hardware approval refused")
                with self.assertRaisesRegex(ValueError, "hardware approval refused"):
                    m.main(["migrate", sha], direct=approval)
                trace.run_migration.assert_not_called()
                approval.authorize.side_effect = None
                trace.reset_mock()
                rs.host_lock.reset_mock()
                self.assertEqual(m.main(["migrate", sha], direct=approval), 0)

            self.assertEqual([c.args for c in rs.host_lock.call_args_list],
                             [("gateway-tools",), ("console",), ("gateway-role",)])
            self.assertTrue(rs.host_lock.call_args.kwargs["shared"])
            rs.require_owner_go.assert_not_called()
            rs.resolve.assert_called_with(github, "arcforgelabs/platform", "read", sha, trains=False)
            rs.ci_gate_passed.assert_called_with("arcforgelabs/platform", sha)
            expected = ["approval.qualify", "checkout"]
            if operation in ("console-d1-0041", "console-d1-0043"):
                expected.append("read_history")
            expected += ["approval.authorize", "run_migration", "approval.finish"]
            self.assertEqual([c[0] for c in trace.mock_calls], expected)
            approval.authorize.assert_called_once_with("arcforge-console-orders", sha)
            approval.finish.assert_called_once_with(0)

    def test_archive_migrator_refuses_changed_executor_sql_and_history_prefix(self):
        files = ("scripts/console/migrate.py", "ui/worker/migrations/0027_box_archives.sql",
                 "ui/worker/migrations/SHA256SUMS")
        with tempfile.TemporaryDirectory() as work:
            for file in files:
                target = Path(work, file)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / file, target)
            m.verify_archive_migrator(work)
            for file in files:
                with self.subTest(file=file):
                    target = Path(work, file)
                    target.write_bytes(b"# unexpected content\n" + target.read_bytes())
                    with self.assertRaisesRegex(ValueError, "reviewed SQL"):
                        m.verify_archive_migrator(work)
                    shutil.copyfile(ROOT / file, target)

    def test_direct_console_0041_pins_executor_and_complete_manifest(self):
        files = ("scripts/console/migrate.py", "ui/worker/migrations/SHA256SUMS")
        with tempfile.TemporaryDirectory() as work:
            for file in files:
                target = Path(work, file)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / file, target)
            # A previous approval must never admit the new 0043 migration.
            with self.assertRaisesRegex(ValueError, "reviewed migration list"):
                m.verify_console_0041_migrator(work)
            reef = Path(work, "scripts/console/migrate-reef.py")
            shutil.copyfile(ROOT / "scripts/console/migrate-reef.py", reef)
            with self.assertRaisesRegex(ValueError, "0042"):
                m.verify_console_0042_migrator(work)
            # The 0043 approval must not admit the Access migration.
            with self.assertRaisesRegex(ValueError, "0043"):
                m.verify_console_0043_migrator(work)
            historical_manifest(Path(work, files[1]), b"0043_reef_reason.sql")
            m.verify_console_0043_migrator(work)
            reef.write_bytes(reef.read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "0043"):
                m.verify_console_0043_migrator(work)
            shutil.copyfile(ROOT / "scripts/console/migrate-reef.py", reef)
            historical_manifest(Path(work, files[1]), b"0041_support_request_channel.sql")
            with self.assertRaisesRegex(ValueError, "0043"):
                m.verify_console_0043_migrator(work)
            m.verify_console_0041_migrator(work)
            for file in files:
                with self.subTest(file=file):
                    target = Path(work, file)
                    original = target.read_bytes()
                    target.write_bytes(original + b"\n")
                    with self.assertRaisesRegex(ValueError, "reviewed migration list"):
                        m.verify_console_0041_migrator(work)
                    target.write_bytes(original)

    def test_unsafe_inputs_and_nonroot_never_load_owner(self):
        with patch.object(m.importlib.machinery, "SourceFileLoader") as load:
            for argv in ([], ["migrate", "dev"], ["migrate", "main", "--sql"], ["apply", "main"], ["state-key", "main"], ["configure", "main"], ["stripe-values", "dev"], ["migrate", "a" * 40 + ";id"]):
                with self.assertRaises(SystemExit):
                    m.main(argv)
            with patch.object(m.os, "geteuid", return_value=1000), self.assertRaises(SystemExit):
                m.main(["migrate", "main"])
            load.assert_not_called()

    def test_main_ancestry_and_orphan_apply_gate_precede_fixed_dispatch(self):
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config.json"
            config.write_text(json.dumps({"repo": "arcforgelabs/platform"}))
            seen = []
            rs = types.SimpleNamespace(CONFIG=str(config), LIBEXEC="/installed", PATH="/fixed/bin", ROLE_LOCK="gateway-role")
            # Hardware is a separate boundary from this dispatch fixture.
            rs.require_owner_go = lambda tool, args: None
            rs.host_lock = lambda name, shared=False: (seen.append((name, shared)) or 9)
            tt = types.SimpleNamespace(installation_token=lambda permissions: "private-token", github=object())
            ps = types.SimpleNamespace(tarball=lambda *args: contextlib.nullcontext(io.BytesIO()))
            rs.load = lambda name, path: job_context if name == "platform_job_context" else tt if name == "platform_github_token" else ps
            rs.resolve = lambda *args: "b" * 40
            rs.unpack = lambda stream, dest, tops: Path(dest, "SOURCE").write_text(tops[0])
            rs.installed_source = lambda: types.SimpleNamespace(checkout=lambda sha, dest: rs.unpack(None, dest, ("arcforgelabs-platform-" + sha,)))
            job_context = types.SimpleNamespace(start=lambda *a, **kw: contextlib.nullcontext(None))
            fake_loader = types.SimpleNamespace(name="test_owner", exec_module=lambda module: module.__dict__.update(rs.__dict__))
            fake_spec = importlib.util.spec_from_loader("test_owner", loader=None)
            temporary_directory = tempfile.TemporaryDirectory
            def run(cmd, **kwargs):
                if cmd[0] == "/usr/bin/systemctl":
                    return types.SimpleNamespace(stdout="", returncode=0)
                self.assertEqual(cmd, ["/usr/bin/python3", "-I", "scripts/console/migrate.py"])
                self.assertIn("arcforgelabs-platform-" + "b" * 40, Path(kwargs["cwd"], "SOURCE").read_text())
                self.assertNotIn("private-token", str(kwargs))
                self.assertEqual(kwargs["pass_fds"], [9, 9])
                return types.SimpleNamespace(returncode=0)
            with patch.object(m.os, "geteuid", return_value=0), patch.object(m.importlib.machinery, "SourceFileLoader", return_value=fake_loader), patch.object(m.importlib.util, "spec_from_loader", return_value=fake_spec), patch.object(m.tempfile, "TemporaryDirectory", side_effect=lambda **kw: temporary_directory(dir=work)), patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(m.main(["migrate", "main"]), 0)
                self.assertIn(("console", False), seen)
                self.assertIn(("gateway-role", True), seen)
                # runner-token reads tofu/console: platform-tofu output takes that lock, not this job.
                seen.clear()
                with patch.object(m, "runner_token", return_value=0) as placed:
                    self.assertEqual(m.main(["runner-token", "main"]), 0)
                self.assertEqual(seen, [("gateway-role", True)])
                self.assertEqual(placed.call_args.args[1], {"PATH": "/fixed/bin", "HOME": "/root", "LANG": "C.UTF-8"})
                # account-values writes apply/console.env: it holds the console lock, and gets the owner of the OpenBao sign-in.
                seen.clear()
                loaded = []
                rs.load = lambda name, path: (loaded.append((name, path)) or (job_context if name == "platform_job_context" else tt if name == "platform_github_token" else ps))
                with patch.object(m, "account_values", return_value=0) as placed:
                    self.assertEqual(m.main(["account-values", "b" * 40]), 0)
                self.assertEqual(seen, [("console", False), ("gateway-role", True)])
                self.assertEqual(loaded[-1], ("platform_gateway_deployment", m.TOOLS + "/sbin/platform-customer-gateway"))
                self.assertIs(placed.call_args.args[2], ps)
                with patch.object(m.subprocess, "run", return_value=types.SimpleNamespace(stdout="platform-apply-console-1700000000-42.service loaded active running x")), self.assertRaises(ValueError):
                    m.main(["migrate", "main"])
                rs.resolve = lambda *args: (_ for _ in ()).throw(ValueError("off-main"))
                with self.assertRaisesRegex(ValueError, "off-main"):
                    m.main(["migrate", "c" * 40])



class StripeValues(unittest.TestCase):
    COUPONS = {"arcforge-team-server": {"coupon": "Zk3_xY-9", "products": ["team-server"]}}

    GST = {"exclusive": "txr_1AbCd", "inclusive": "txr_2AbCd"}

    def outputs(self, secret="whsec_" + "a1" * 20, prices=None, packs=None, coupons=COUPONS, gst=None, portal=None):
        return json.dumps({"promotion_coupons": {"value": coupons}, "gst_tax_rates": {"value": gst}, "portal_configuration_id": {"value": portal}, "webhook_secret": {"sensitive": True, "value": secret},
                           "box_price_ids": {"value": prices if prices is not None else {"team-server": "price_2AbCdEfGh", "personal": "price_1AbCdEfGh"}},
                           "credit_packs": {"value": packs if packs is not None else [{"sku": "credits-20", "label": "A$20 credits", "price_id": "price_3AbCdEfGh", "price_cents": 2000, "commit_cents": 1818}]}}).encode()

    def test_places_the_secret_on_stdin_only_and_never_prints_it(self):
        calls = []
        def run(cmd, **kw):
            if cmd[0] == m.PLATFORM_TOFU:
                self.assertEqual(cmd[1:], ["output", "tofu/stripe"])
                return types.SimpleNamespace(returncode=0, stdout=self.outputs())
            self.assertEqual(cmd[0], m.PLACE_KEY)
            self.assertNotIn("whsec_", " ".join(cmd))
            calls.append((cmd[1], cmd[2], kw["input"].decode()))
            return types.SimpleNamespace(returncode=0)
        with patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.stripe_values("/trusted", {}), 0)
        self.assertNotIn("whsec_", out.getvalue())
        self.assertEqual([(t, n) for t, n, _ in calls], [("apply/console.env", "TF_VAR_stripe_webhook_secret"),
                                                         ("apply/console.env", "TF_VAR_checkout_price_ids"),
                                                         ("plan/console.env", "TF_VAR_checkout_price_ids"),
                                                         ("apply/console.env", "TF_VAR_credit_packs"),
                                                         ("plan/console.env", "TF_VAR_credit_packs"),
                                                         ("apply/console.env", "TF_VAR_checkout_coupons"),
                                                         ("plan/console.env", "TF_VAR_checkout_coupons")])
        self.assertEqual(calls[5][2], '{"arcforge-team-server":{"coupon":"Zk3_xY-9","products":["team-server"]}}')
        self.assertEqual(json.loads(calls[3][2])[0]["commit_cents"], 1818)
        self.assertEqual(calls[1][2], '{"personal":"price_1AbCdEfGh","team-server":"price_2AbCdEfGh"}')

    def test_places_the_gst_tax_rates_in_both_console_files_once_made(self):
        calls = []
        def run(cmd, **kw):
            if cmd[0] == m.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=self.outputs(gst=self.GST))
            calls.append((cmd[1], cmd[2], kw["input"].decode()))
            return types.SimpleNamespace(returncode=0)
        with patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.stripe_values("/trusted", {}), 0)
        self.assertEqual([c for c in calls if c[1] == "TF_VAR_gst_tax_rates"],
                         [("apply/console.env", "TF_VAR_gst_tax_rates", '{"exclusive":"txr_1AbCd","inclusive":"txr_2AbCd"}'),
                          ("plan/console.env", "TF_VAR_gst_tax_rates", '{"exclusive":"txr_1AbCd","inclusive":"txr_2AbCd"}')])
        self.assertIn("GST tax rates placed", out.getvalue())

    def test_places_the_portal_configuration_in_both_console_files_once_made(self):
        calls = []
        def run(cmd, **kw):
            if cmd[0] == m.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=self.outputs(gst=self.GST, portal="bpc_1AbCd"))
            calls.append((cmd[1], cmd[2], kw["input"].decode()))
            return types.SimpleNamespace(returncode=0)
        with patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.stripe_values("/trusted", {}), 0)
        self.assertEqual([c for c in calls if c[1] == "TF_VAR_portal_configuration"],
                         [("apply/console.env", "TF_VAR_portal_configuration", "bpc_1AbCd"),
                          ("plan/console.env", "TF_VAR_portal_configuration", "bpc_1AbCd")])
        self.assertIn("portal placed", out.getvalue())
        calls.clear()
        def bad(cmd, **kw):
            if cmd[0] == m.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=self.outputs(portal="cs_evil"))
            calls.append(cmd)
            return types.SimpleNamespace(returncode=0)
        with patch.object(m.subprocess, "run", side_effect=bad), self.assertRaises(ValueError):
            m.stripe_values("/trusted", {})
        self.assertEqual(calls, [])

    def test_refuses_missing_or_malformed_outputs_before_any_write(self):
        for data in (self.outputs(secret=None), self.outputs(secret="sk_test_x"), self.outputs(prices={}),
                     self.outputs(prices={"personal": "prod_1AbCdEfGh"}), self.outputs(prices={"Bad Key": "price_1AbCdEfGh"}), self.outputs(packs=[]),
                     self.outputs(coupons=None), self.outputs(coupons={"deal": {"coupon": "a b", "products": ["x"]}}),
                     self.outputs(coupons={"deal": {"coupon": "co_1", "products": []}}),
                     self.outputs(coupons={"deal": {"coupon": "co_1", "products": ["x"], "code": "GUESS"}}),
                     self.outputs(gst={"exclusive": "txr_1AbCd"}), self.outputs(gst={"exclusive": "10", "inclusive": "txr_2AbCd"})):
            def run(cmd, data=data, **kw):
                if cmd[0] == m.PLATFORM_TOFU:
                    return types.SimpleNamespace(returncode=0, stdout=data)
                raise AssertionError("no write on a bad output")
            with patch.object(m.subprocess, "run", side_effect=run), self.assertRaises(ValueError):
                m.stripe_values("/trusted", {})


class RunnerToken(unittest.TestCase):
    TOKEN = {"client_id": "0123456789abcdef0123456789abcdef.access", "client_secret": "5ec" * 20}

    def test_places_the_token_on_stdin_only_and_never_prints_it(self):
        calls = []
        def run(cmd, **kw):
            if cmd[0] == m.PLATFORM_TOFU:
                self.assertEqual(cmd[1:], ["output", "tofu/console"])
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(
                    {"order_runner_api_token": {"sensitive": True, "value": self.TOKEN}, "other": {"value": 1}}).encode())
            self.assertNotIn("5ec", " ".join(cmd))
            calls.append((cmd, json.loads(kw["input"])))
            return types.SimpleNamespace(returncode=0)
        with patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.runner_token("/trusted", {}), 0)
        self.assertNotIn("5ec", out.getvalue())
        self.assertEqual(calls, [([m.PLACE_KEY, "order-runner/runner-api-token.json", "--replace"], self.TOKEN)])

    def test_attended_preview_gate(self):
        for name, terminal, errors in (("other", True, True), ("samuel", False, True), ("samuel", True, False)):
            with patch.dict(m.os.environ, {"SUDO_USER": name}), patch.object(m.sys.stdin, "isatty", return_value=terminal), \
                    patch.object(m.sys.stderr, "isatty", return_value=errors), self.assertRaisesRegex(m.Refused, "private terminal"):
                m.main(["staff-preview-token", "b" * 40])

    def test_separate_preview_placement(self):
        preview = {"client_id": "preview.access", "client_secret": "private-fixture"}
        writer = {"sensitive": True, "value": self.TOKEN}
        def place(entry, status=0):
            outputs = {"order_runner_api_token": writer, "staff_preview_api_token": entry}
            with patch.object(m, "provider_run", return_value=types.SimpleNamespace(
                    returncode=0, stdout=json.dumps(outputs).encode())), patch.object(
                    m.subprocess, "run", return_value=types.SimpleNamespace(returncode=status)) as run:
                try:
                    return m.staff_preview_token("/trusted", {})
                finally:
                    if entry == {"sensitive": True, "value": preview}:
                        run.assert_called_once_with([m.PLACE_KEY, "--openbao", "plan/staff-runner.env",
                                                     "RUNNER_SERVICE"], input=json.dumps(preview).encode(), env={})
                    else:
                        run.assert_not_called()
        for entry in (None, writer, {"sensitive": False, "value": preview},
                      {"sensitive": True, "value": dict(preview, client_id=self.TOKEN["client_id"])},
                      {"sensitive": True, "value": dict(preview, client_secret=self.TOKEN["client_secret"])}):
            with self.assertRaises(m.Refused):
                place(entry)
        good = {"sensitive": True, "value": preview}
        self.assertEqual(place(good), 0)
        with self.assertRaisesRegex(m.Refused, "before any retry"):
            place(good, 1)
        with self.assertRaises(m.Refused):
            m.main(["staff-preview-token", "main"])

    def test_refuses_a_stack_with_no_runner_token_before_any_write(self):
        for value in (None, {}, {"client_id": "x"}, {**TOKEN_EXTRA, "more": "x"}, "text"):
            def run(cmd, value=value, **kw):
                if cmd[0] == m.PLATFORM_TOFU:
                    return types.SimpleNamespace(returncode=0, stdout=json.dumps({"order_runner_api_token": {"value": value}}).encode())
                raise AssertionError("no write on a bad output")
            with patch.object(m.subprocess, "run", side_effect=run), self.assertRaises(ValueError):
                m.runner_token("/trusted", {})


TOKEN_EXTRA = RunnerToken.TOKEN


class AccountValues(unittest.TestCase):
    CLIENT = {"client_id": "console-accounts", "client_secret": "Kc5ecret" * 4}
    ACCESS = {"client_id": "0123456789abcdef0123456789abcdef.access", "client_secret": "acce55" * 10}
    ORIGIN = "https://accounts-admin.arcforge.au"

    def setUp(self):
        # The real place-key's forms: the job checks all four values with them before any write.
        p = patch.object(m, "PLACE_KEY", str(PATH.parents[4] / "scripts/gateway/place-key")); p.start(); self.addCleanup(p.stop)
        self.kv = {m.ACCOUNT_CLIENT: dict(self.CLIENT), m.ACCOUNT_ACCESS: dict(self.ACCESS)}
        self.origin, self.tofu_code, self.refuse_at, self.calls, self.sessions = self.ORIGIN, 0, None, [], []

        @contextlib.contextmanager
        def openbao():
            self.sessions.append("open")

            def request(method, path, body=None, missing=False):
                self.assertEqual((method, body, missing), ("GET", None, True))  # this job only reads
                self.assertTrue(path.startswith("secret/data/"))
                data = self.kv.get(path[len("secret/data/"):])
                return None if data is None else {"data": {"data": data}}
            try:
                yield request
            finally:
                self.sessions.append("closed")
        import re
        self.owner = types.SimpleNamespace(openbao=openbao, VALUE=re.compile(r"[\x21-\x7e]{1,4096}"),
                                           kv_data=lambda reply: reply["data"]["data"])

    def run_cmd(self, cmd, **kw):
        if cmd[0] == m.PLATFORM_TOFU:
            self.assertEqual(cmd[1:], ["output", "tofu/keycloak-host"])
            return types.SimpleNamespace(returncode=self.tofu_code, stdout=json.dumps(
                {"admin_api_origin": {"value": self.origin}, "admin_api_service_token": {"sensitive": True, "value": {"client_secret": "state-only"}}}).encode())
        self.assertEqual((cmd[0], cmd[1], cmd[3:]), (m.PLACE_KEY, "apply/console.env", ["--replace"]))
        for secret in (self.CLIENT["client_secret"], self.ACCESS["client_secret"], self.ACCESS["client_id"]):
            self.assertNotIn(secret, " ".join(cmd))
        self.calls.append((cmd[2], kw["input"].decode()))
        return types.SimpleNamespace(returncode=1 if cmd[2] == self.refuse_at else 0)

    def job(self):
        with patch.object(m.subprocess, "run", side_effect=self.run_cmd), contextlib.redirect_stdout(io.StringIO()) as out, \
             contextlib.redirect_stderr(io.StringIO()) as err:
            try:
                return m.account_values("/trusted", {}, self.owner)
            finally:
                self.out = out.getvalue() + err.getvalue()
                for secret in (self.CLIENT["client_secret"], self.ACCESS["client_secret"], self.ACCESS["client_id"], "state-only"):
                    self.assertNotIn(secret, self.out)

    def test_places_the_four_values_on_stdin_only_and_never_prints_one(self):
        self.assertEqual(self.job(), 0)
        self.assertEqual(self.calls, [("TF_VAR_keycloak_admin_origin", self.ORIGIN),
                                      ("TF_VAR_keycloak_client_secret", self.CLIENT["client_secret"]),
                                      ("TF_VAR_keycloak_access_client_id", self.ACCESS["client_id"]),
                                      ("TF_VAR_keycloak_access_client_secret", self.ACCESS["client_secret"])])
        self.assertEqual(self.sessions, ["open", "closed"])  # the OpenBao sign-in ends before any write
        self.assertIn("are placed in apply/console.env; run a console apply next", self.out)

    def test_each_missing_part_stops_the_job_with_its_own_cause_before_any_write(self):
        def no_origin():
            self.origin = ""

        def other_origin():
            self.origin = "https://accounts-admin.example.com"

        def tofu_failed():
            self.tofu_code = 1

        def no_client():
            del self.kv[m.ACCOUNT_CLIENT]

        def no_access():
            del self.kv[m.ACCOUNT_ACCESS]

        def more_fields():
            self.kv[m.ACCOUNT_ACCESS]["note"] = "x"

        def not_text():
            self.kv[m.ACCOUNT_ACCESS]["client_secret"] = 7

        def other_client():
            self.kv[m.ACCOUNT_CLIENT]["client_id"] = "console"

        def last_value_bad():  # OpenBao takes it, place-key would not: no value is written
            self.kv[m.ACCOUNT_ACCESS]["client_secret"] = "short"
        for change, said in ((last_value_bad, "the value for TF_VAR_keycloak_access_client_secret is not in the form place-key takes"),
                             (no_origin, "tofu/keycloak-host has no admin API address"), (other_origin, "has no admin API address"),
                             (tofu_failed, "could not read tofu/keycloak-host's outputs"),
                             (no_client, "OpenBao has no secret/keycloak-customer/console-accounts-client; run platform-keycloak console-handoff first"),
                             (no_access, "OpenBao has no secret/keycloak-customer/admin-api-token"),
                             (more_fields, "admin-api-token does not hold exactly client_id and client_secret"),
                             (not_text, "does not hold exactly client_id and client_secret"),
                             (other_client, "is not the client console-accounts")):
            with self.subTest(change=change.__name__):
                self.setUp()
                change()
                with self.assertRaisesRegex(m.Refused, said + ".*nothing changed"):
                    self.job()
                self.assertEqual(self.calls, [])

    def test_a_value_that_place_key_refuses_says_how_many_are_placed(self):
        self.refuse_at = "TF_VAR_keycloak_admin_origin"
        with self.assertRaisesRegex(m.Refused, "place-key did not take TF_VAR_keycloak_admin_origin; nothing changed"):
            self.job()
        self.setUp()
        self.refuse_at = "TF_VAR_keycloak_access_client_id"
        with self.assertRaisesRegex(m.Refused, "place-key did not take TF_VAR_keycloak_access_client_id; 2 of 4 values are placed"):
            self.job()
        self.assertEqual(len(self.calls), 3)

    def test_the_real_place_key_takes_each_value_of_the_job(self):
        import importlib.machinery as machinery
        root = PATH.parents[4]
        loader = machinery.SourceFileLoader("place_key_real", str(root / "scripts/gateway/place-key"))
        pk = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(pk)
        for name, value in (("TF_VAR_keycloak_admin_origin", self.ORIGIN), ("TF_VAR_keycloak_client_secret", self.CLIENT["client_secret"]),
                            ("TF_VAR_keycloak_access_client_id", self.ACCESS["client_id"]),
                            ("TF_VAR_keycloak_access_client_secret", self.ACCESS["client_secret"])):
            self.assertIn(name, pk.NAMES)
            self.assertIn(name, pk.CONSOLE_ACCOUNT_NAMES)
            self.assertTrue(pk.VALUE_RES.get(name, pk.VALUE_RE).match(value), name)
        self.assertTrue(m.ORIGIN.fullmatch(self.ORIGIN) and pk.VALUE_RES["TF_VAR_keycloak_admin_origin"].match(self.ORIGIN))

    def test_the_owner_tool_has_what_the_job_uses(self):
        # The job loads platform-customer-gateway on the gateway; the tests above use a stand-in.
        loader = importlib.machinery.SourceFileLoader("customer_gateway_real", str(PATH.parent / "platform-customer-gateway"))
        owner = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(owner)
        self.assertTrue(callable(owner.openbao) and callable(owner.kv_data) and hasattr(owner.VALUE, "fullmatch"))


class FakeMetronome:
    """The Metronome calls the job makes, on an in-memory account."""
    AUD = "876f700e-bb2a-48d4-85e6-aa30f23fa150"

    def __init__(self):
        self.n = 0
        self.metrics, self.products, self.cards, self.rates, self.writes = [], [], [], [], []
        self.types = [{"id": "2714e483-4ff1-48e4-9e25-ac732e8f24f2", "name": "USD (cents)", "is_currency": True},
                      {"id": self.AUD, "name": "AUD", "is_currency": True}]

    def uuid(self):
        self.n += 1
        return f"00000000-0000-4000-8000-{self.n:012d}"

    def __call__(self, path, body=None):
        base, _, query = path.partition("?")
        if base == "/v1/credit-types/list":
            # Two pages: the job must follow next_page.
            return {"data": self.types[:1], "next_page": "p2"} if "next_page" not in query else {"data": self.types[1:]}
        if base == "/v1/billable-metrics":
            return {"data": self.metrics}
        if base == "/v1/contract-pricing/products/list":
            return {"data": self.products}
        if base == "/v1/contract-pricing/rate-cards/list":
            return {"data": self.cards}
        if base == "/v1/contract-pricing/rate-cards/getRates":
            held = [r for r in self.rates if r["rate_card_id"] == body["rate_card_id"] and r["starting_at"] <= body["at"]]
            return {"data": [{"product_id": r["product_id"], "rate": {"price": r["price"]}} for r in held[-1:]]}
        self.writes.append(base)
        made = self.uuid()
        if base == "/v1/billable-metrics/create":
            self.metrics.append({"id": made, "name": body["name"], "event_type_filter": body["event_type_filter"],
                                 "aggregation_type": body["aggregation_type"].lower(), "aggregation_key": body["aggregation_key"]})
        elif base == "/v1/contract-pricing/products/create":
            current = {k: v for k, v in body.items() if k != "type"}
            if "quantity_conversion" in current:
                current["quantity_conversion"] = {**current["quantity_conversion"], "operation": "divide"}
            self.products.append({"id": made, "type": body["type"], "current": current})
        elif base == "/v1/contract-pricing/rate-cards/create":
            self.cards.append({"id": made, "name": body["name"], "fiat_credit_type": {"id": body["fiat_credit_type_id"], "name": "AUD"}})
        elif base == "/v1/contract-pricing/rate-cards/addRate":
            self.rates.append(body)
        else:
            raise AssertionError("unexpected Metronome call " + path)
        return {"data": {"id": made}}


class MetronomeValues(unittest.TestCase):
    NOW = __import__("datetime").datetime(2026, 11, 16, 7, 42, 5, tzinfo=__import__("datetime").timezone.utc)

    def setUp(self):
        # The real place-key's forms: the job checks the line with them before any write.
        p = patch.object(m, "PLACE_KEY", str(PATH.parents[4] / "scripts/gateway/place-key")); p.start(); self.addCleanup(p.stop)
        self.dest = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.dest)
        self.rate(1.53)
        self.metronome, self.placed = FakeMetronome(), []

    def rate(self, value):
        os.makedirs(os.path.join(self.dest, "catalogue"), exist_ok=True)
        Path(self.dest, "catalogue/router.json").write_text(json.dumps({"router_aud_per_usd": value, "box_template": {}}))

    def job(self):
        def run(cmd, **kw):
            self.assertEqual((cmd[0], cmd[2:]), (m.PLACE_KEY, ["TF_VAR_metronome_config", "--replace"]))
            self.placed.append((cmd[1], kw["input"].decode()))
            return types.SimpleNamespace(returncode=0)
        with patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()) as out:
            code = m.metronome_values(self.dest, {}, call=self.metronome, now=self.NOW)
        self.out = out.getvalue()
        return code

    def test_makes_the_objects_once_and_places_the_five_ids_in_both_console_files(self):
        self.assertEqual(self.job(), 0)
        f = self.metronome
        self.assertEqual(f.writes, ["/v1/billable-metrics/create"] + ["/v1/contract-pricing/products/create"] * 3
                         + ["/v1/contract-pricing/rate-cards/create", "/v1/contract-pricing/rate-cards/addRate"])
        self.assertEqual(f.metrics[0]["aggregation_key"], "cost_micro_usd")
        ai = f.products[0]
        self.assertEqual((ai["type"], ai["current"]["name"], ai["current"]["billable_metric_id"]), ("USAGE", "AI use", f.metrics[0]["id"]))
        self.assertEqual(ai["current"]["quantity_conversion"]["conversion_factor"], 1000000)
        self.assertEqual(f.rates, [{"rate_card_id": f.cards[0]["id"], "product_id": ai["id"], "starting_at": "2026-11-16T07:00:00.000Z",
                                    "entitled": True, "rate_type": "FLAT", "price": 1.53, "credit_type_id": f.AUD}])
        self.assertEqual([t for t, _ in self.placed], ["apply/console.env", "plan/console.env"])
        ids = json.loads(self.placed[0][1])
        self.assertEqual(list(ids), ["rate_card_id", "credit_product_id", "credit_type_id", "ai_product_id", "allowance_product_id"])
        self.assertEqual((ids["credit_type_id"], ids["ai_product_id"], ids["rate_card_id"]), (f.AUD, ai["id"], f.cards[0]["id"]))
        self.assertEqual(self.placed[0][1], self.placed[1][1])
        self.assertIn("A$1.53 per US$ of cost", self.out)

    def test_a_second_run_changes_nothing_in_metronome_and_places_the_same_ids(self):
        self.job()
        first, self.placed, self.metronome.writes = self.placed[0][1], [], []
        self.job()
        self.assertEqual(self.metronome.writes, [])
        self.assertEqual(self.placed[0][1], first)

    def test_a_new_catalogue_rate_adds_one_rate_from_this_hour(self):
        self.job()
        self.metronome.writes = []
        self.rate(1.6)
        self.job()
        self.assertEqual(self.metronome.writes, ["/v1/contract-pricing/rate-cards/addRate"])
        self.assertEqual(self.metronome.rates[-1]["price"], 1.6)

    def test_stops_before_any_write_when_an_object_is_not_the_one_this_job_makes(self):
        def no_aud(f):
            f.types = f.types[:1]

        def other_metric(f):
            f.metrics.append({"id": f.uuid(), "name": "router_usage", "event_type_filter": {"in_values": ["claw_day"]},
                              "aggregation_type": "count"})

        def ai_is_fixed(f):
            f.products.append({"id": f.uuid(), "type": "FIXED", "current": {"name": "AI use"}})

        def card_in_usd(f):
            f.cards.append({"id": f.uuid(), "name": "Arc Forge AUD", "fiat_credit_type": {"id": f.types[0]["id"]}})

        def bad_rate(f):
            self.rate(15)
        for change, said in ((no_aud, "no AUD currency"), (other_metric, "metric router_usage counts something else"),
                             (ai_is_fixed, "product AI use is not the one this job makes"),
                             (card_in_usd, "rate card Arc Forge AUD is not one AUD card"),
                             (bad_rate, "no router_aud_per_usd between 0.5 and 5")):
            with self.subTest(change=change.__name__):
                self.setUp()
                change(self.metronome)
                writes = list(self.metronome.writes)
                with self.assertRaisesRegex(m.Refused, said):
                    self.job()
                self.assertEqual(self.placed, [])
                if change in (no_aud, other_metric, bad_rate):
                    self.assertEqual(self.metronome.writes, writes)

    def test_the_https_call_names_the_path_and_status_never_the_key_or_the_body(self):
        import urllib.error
        error = urllib.error.HTTPError(m.METRONOME + "/v1/credit-types/list", 401, "no", {}, io.BytesIO(b"secret body"))
        with patch.object(m.urllib.request, "urlopen", side_effect=error) as opened:
            with self.assertRaises(m.Refused) as refused:
                m.metronome_https("mtr-key-123456")("/v1/credit-types/list?next_page=x")
        self.assertEqual(str(refused.exception), "Metronome answered 401 to /v1/credit-types/list")
        self.assertEqual(opened.call_args.args[0].get_header("Authorization"), "Bearer mtr-key-123456")

    def shared(self):
        f = self.metronome
        card, usage = f.uuid(), f.uuid()
        f.cards.append(dict(name="Arc Forge prepaid AUD", id=card, fiat_credit_type=dict(id=f.AUD)))
        owner = Mock(PREPAID_PRODUCT=usage)
        row = dict(product_id=usage, entitled=False, rate=dict(rate_type="FLAT", price=1, credit_type=dict(id=f.AUD)))

        def call(path, body=None):
            if path.endswith("/getRates"):
                self.assertEqual(body["rate_card_id"], card)
                return {"data": [row]}
            return f(path, body)
        return owner, row, call

    def test_shared_setup_reuses_the_existing_card_and_creates_only_paid_credit(self):
        owner, row, call = self.shared()
        ids = m.shared_prepaid_setup(call, owner, self.NOW)
        owner.prepaid_catalogue.assert_called_once()
        self.assertEqual(owner.verify_aud_unit.call_args.args[1], self.metronome.AUD)
        self.assertEqual(ids["usage_product_id"], row["product_id"])
        self.assertEqual(ids["credit_product_id"], self.metronome.products[0]["id"])
        self.assertEqual(ids, m.shared_prepaid_setup(call, owner, self.NOW))
        self.assertEqual(self.metronome.writes, ["/v1/contract-pricing/products/create"])
        self.assertTrue(m.place_key_forms().VALUE_RES["TF_VAR_metronome_config"].fullmatch(
            json.dumps(ids, separators=(",", ":"))))

    def test_shared_setup_refuses_wrong_rate_or_missing_card_without_legacy_writes(self):
        owner, row, call = self.shared()
        for price in [True, 0.01, 100]:
            row["rate"]["price"] = price
            with self.assertRaises(m.Refused):
                m.shared_prepaid_setup(call, owner, self.NOW)
        row["rate"]["price"] = 1
        self.metronome.cards.clear()
        with self.assertRaises(m.Refused):
            m.shared_prepaid_setup(call, owner, self.NOW)
        self.assertFalse(self.metronome.writes)

    def test_live_setup_requires_both_files_and_current_installed_source(self):
        rs, forms = Mock(PATH="/usr/bin"), Mock()
        rs.installed_source.return_value.selected.return_value = "b" * 40
        with patch.object(m, "place_key_forms", return_value=forms), patch.object(m, "metronome_values") as run, \
             patch.dict(os.environ, SUDO_USER="samuel"):
            for modes, head in [(["live", "sandbox"], "b"), (["live", "live"], "a")]:
                forms.read_env_value.side_effect = modes
                with self.assertRaises(m.Refused):
                    m.dispatch(rs, ["metronome-values", head * 40], self.dest, [], None, head * 40)
            run.assert_not_called()
            forms.read_env_value.side_effect = ["live", "live"]
            m.dispatch(rs, ["metronome-values", "b" * 40], self.dest, [], None, "b" * 40)
            self.assertIs(run.call_args.kwargs["shared"], rs.load.return_value)

    def test_the_job_reads_the_key_from_the_apply_console_file_only(self):
        seen = []

        def read(secrets, source, name):
            seen.append((secrets, source, name))
            return "mtr-key-123456"
        pk = m.place_key_forms()
        pk.read_env_value = read
        with patch.object(m, "place_key_forms", return_value=pk), \
             patch.object(m, "metronome_https", return_value=self.metronome) as https, \
             patch.object(m.subprocess, "run", return_value=types.SimpleNamespace(returncode=0)), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.metronome_values(self.dest, {}, now=self.NOW), 0)
        self.assertEqual(seen, [("/etc/arcforge/secrets/platform", "apply/console.env", "TF_VAR_metronome_api_key")])
        https.assert_called_once_with("mtr-key-123456")
        self.assertNotIn("mtr-key", out.getvalue())


class PostgresJobs(unittest.TestCase):
    """pg-setup, pg-count, pg-copy, pg-copy-back: the console runner API answers, counts only (#1909)."""

    def fake(self, answers):
        calls = []

        def call(method, path, body=None):
            calls.append((method, path, body))
            return answers[path]
        return call, calls

    COPY = {"written": False, "match": False, "tables": [
        {"table": "account_audit", "d1": 3, "postgres": 0, "match": False}]}

    def test_setup_prints_the_schema_state_only(self):
        call, calls = self.fake({"/api/runner/pg/setup": {
            "roles": "ok", "schema": "migrated", "version": 1, "applied": [1], "passwords": "set",
            "open": {"public_create": False, "temp": True}}})
        out = io.StringIO()
        self.assertEqual(m.pg_job("pg-setup", call, out), 0)
        self.assertEqual(calls, [("POST", "/api/runner/pg/setup", {})])
        self.assertIn("schema version 1 (migrated, applied 1)", out.getvalue())
        self.assertIn("still open to PUBLIC: temp", out.getvalue())

    def test_an_old_or_odd_setup_answer_is_refused(self):
        call, _ = self.fake({"/api/runner/pg/setup": {"roles": "ok", "schema": "made", "passwords": "set"}})
        with self.assertRaises(m.Refused):
            m.pg_job("pg-setup", call, io.StringIO())

    def test_count_writes_nothing_and_a_difference_is_not_a_stop(self):
        call, calls = self.fake({"/api/runner/pg/copy": self.COPY})
        out = io.StringIO()
        self.assertEqual(m.pg_job("pg-count", call, out), 0)
        self.assertEqual(calls, [("POST", "/api/runner/pg/copy", {"write": False})])
        self.assertIn("account_audit d1=3 postgres=0 DIFFERENT", out.getvalue())

    def test_a_refused_copy_names_the_workers_reason(self):
        def call(method, path, body=None):
            raise m.Refused("the runner API answered 409 to /api/runner/pg/copy: copy writes only during the write freeze")
        with self.assertRaises(m.Refused) as stop:
            m.pg_job("pg-copy", call, io.StringIO())
        self.assertIn("write freeze", str(stop.exception))

    def test_a_copy_that_does_not_match_is_rolled_back_and_fails(self):
        undone = {"written": False, "match": False, "tables": self.COPY["tables"]}
        call, calls = self.fake({"/api/runner/pg/copy": undone})
        out = io.StringIO()
        self.assertEqual(m.pg_job("pg-copy", call, out), 1)
        self.assertEqual(calls, [("POST", "/api/runner/pg/copy", {"write": True})])
        self.assertIn("rolled back, nothing kept", out.getvalue())

    def test_a_copy_that_matches_says_copied(self):
        done = {"written": True, "match": True, "tables": [{"table": "t", "d1": 1, "postgres": 1, "match": True}]}
        call, _ = self.fake({"/api/runner/pg/copy": done})
        out = io.StringIO()
        self.assertEqual(m.pg_job("pg-copy", call, out), 0)
        self.assertIn("copied, 1 tables, all match", out.getvalue())

    def test_copy_back_writes_d1_and_fails_on_a_mismatch(self):
        done = {"written": True, "match": True, "tables": [{"table": "t", "d1": 2, "postgres": 2, "match": True}]}
        call, calls = self.fake({"/api/runner/pg/copy-back": done})
        out = io.StringIO()
        self.assertEqual(m.pg_job("pg-copy-back", call, out), 0)
        self.assertEqual(calls, [("POST", "/api/runner/pg/copy-back", {"write": True})])
        self.assertIn("copied back to D1, 1 tables, all match", out.getvalue())
        odd = {"written": True, "match": False, "tables": [{"table": "t", "d1": 1, "postgres": 2, "match": False}]}
        call, _ = self.fake({"/api/runner/pg/copy-back": odd})
        out = io.StringIO()
        self.assertEqual(m.pg_job("pg-copy-back", call, out), 1)
        self.assertIn("D1 CHANGED, NOT VERIFIED", out.getvalue())

    def test_an_answer_with_rows_or_odd_names_is_refused(self):
        bad = {"written": False, "match": True, "tables": [{"table": "x; drop", "d1": 1, "postgres": 1, "match": True}]}
        call, _ = self.fake({"/api/runner/pg/copy": bad})
        with self.assertRaises(m.Refused):
            m.pg_job("pg-count", call, io.StringIO())


class BackupJobs(unittest.TestCase):
    """pg-backups, pg-restore-test, pg-restore, pg-watch, pg-backup-key: the nightly copy (#1918)."""
    OBJ = "console/2026/11/26/20261126T163000Z.acpg"
    LINE = {"object": OBJ, "bytes": 2048, "uploaded": 1_800_000_000_000, "key_id": "0123456789abcdef", "tables": 3, "rows": 7}
    TEST = {"object": OBJ, "written": False, "match": True, "tables": [{"table": "support_tickets", "backup": 1, "postgres": 1, "match": True}]}

    def fake(self, answers):
        calls = []

        def call(method, path, body=None):
            calls.append((method, path, body))
            answer = answers[path]
            if isinstance(answer, Exception):
                raise answer
            return answer
        return call, calls

    def test_backups_lists_names_sizes_and_counts_and_fails_with_no_copy(self):
        call, calls = self.fake({"/api/runner/pg/backups": {"backups": [self.LINE]}})
        out = io.StringIO()
        self.assertEqual(m.pg_backups_job(call, out, now=1_800_000_000 + 7200), 0)
        self.assertEqual(calls, [("GET", "/api/runner/pg/backups", None)])
        self.assertIn(self.OBJ + " 2048 bytes, 3 tables, 7 rows, key 0123456789abcdef, 2.0 h old", out.getvalue())
        call, _ = self.fake({"/api/runner/pg/backups": {"backups": []}})
        self.assertEqual(m.pg_backups_job(call, io.StringIO()), 1)

    def test_an_odd_backup_line_is_refused(self):
        for line in ({**self.LINE, "object": "../x.acpg"}, {**self.LINE, "key_id": ""}, {**self.LINE, "rows": "7"}):
            call, _ = self.fake({"/api/runner/pg/backups": {"backups": [line]}})
            with self.subTest(line=line), self.assertRaises(m.Refused):
                m.pg_backups_job(call, io.StringIO())

    def test_restore_test_and_restore_send_write_and_the_named_copy_only(self):
        call, calls = self.fake({"/api/runner/pg/restore": self.TEST})
        out = io.StringIO()
        self.assertEqual(m.pg_restore_job("pg-restore-test", None, call, out), 0)
        self.assertEqual(m.pg_restore_job("pg-restore-test", "20261126T163000Z", call, io.StringIO()), 0)
        self.assertEqual(calls, [("POST", "/api/runner/pg/restore", {"write": False}),
                                 ("POST", "/api/runner/pg/restore", {"write": False, "object": self.OBJ})])
        self.assertIn("restore test, nothing kept, 1 tables, all match", out.getvalue())
        done = {**self.TEST, "written": True}
        call, calls = self.fake({"/api/runner/pg/restore": done})
        out = io.StringIO()
        self.assertEqual(m.pg_restore_job("pg-restore", None, call, out), 0)
        self.assertEqual(calls[0][2], {"write": True})
        self.assertIn("restored, 1 tables, all match", out.getvalue())
        with self.assertRaises(m.Refused):
            m.object_of("../20261126T163000Z")

    def test_a_restore_that_does_not_match_fails_and_an_odd_answer_is_refused(self):
        bad = {**self.TEST, "match": False, "tables": [{**self.TEST["tables"][0], "postgres": 0, "match": False}]}
        call, _ = self.fake({"/api/runner/pg/restore": bad})
        out = io.StringIO()
        self.assertEqual(m.pg_restore_job("pg-restore", None, call, out), 1)
        self.assertIn("rolled back, nothing kept", out.getvalue())
        self.assertIn("support_tickets backup=1 postgres=0 DIFFERENT", out.getvalue())
        for odd in ({**self.TEST, "written": True}, {**self.TEST, "rows": [{}]},
                    {**self.TEST, "tables": [{"table": "x; drop", "backup": 1, "postgres": 1, "match": True}]}):
            call, _ = self.fake({"/api/runner/pg/restore": odd})
            with self.subTest(odd=odd), self.assertRaises(m.Refused):
                m.pg_restore_job("pg-restore-test", None, call, io.StringIO())

    def read_metrics(self, path):
        return {line.split()[0]: int(line.split()[1]) for line in Path(path).read_text().splitlines() if not line.startswith("#")}

    def test_watch_writes_the_newest_copy_and_the_last_good_restore_test(self):
        with tempfile.TemporaryDirectory() as work:
            textfile = str(Path(work) / "console_pg_backup.prom")
            call, calls = self.fake({"/api/runner/pg/backups": {"backups": [self.LINE]}, "/api/runner/pg/restore": self.TEST})
            self.assertEqual(m.pg_watch(call, textfile, now=1_800_000_100, out=io.StringIO()), 0)
            self.assertEqual(calls[1], ("POST", "/api/runner/pg/restore", {"write": False}))
            self.assertEqual(self.read_metrics(textfile), {
                "arcforge_console_pg_backup_newest_timestamp_seconds": 1_800_000_000,
                "arcforge_console_pg_restore_test_last_success_timestamp_seconds": 1_800_000_100,
                "arcforge_console_pg_watch_last_run_timestamp_seconds": 1_800_000_100})
            self.assertEqual(os.stat(textfile).st_mode & 0o777, 0o644)
            # A failed test keeps the last good time, so the restore alert sees its age.
            call, _ = self.fake({"/api/runner/pg/backups": {"backups": [self.LINE]},
                                 "/api/runner/pg/restore": m.Refused("the runner API answered 409 to /api/runner/pg/restore")})
            self.assertEqual(m.pg_watch(call, textfile, now=1_800_090_000, out=io.StringIO()), 1)
            got = self.read_metrics(textfile)
            self.assertEqual(got["arcforge_console_pg_restore_test_last_success_timestamp_seconds"], 1_800_000_100)
            self.assertEqual(got["arcforge_console_pg_watch_last_run_timestamp_seconds"], 1_800_090_000)
            # No copy at all: newest is 0 (the alert fires) and no restore test runs.
            call, calls = self.fake({"/api/runner/pg/backups": {"backups": []}})
            self.assertEqual(m.pg_watch(call, textfile, now=1_800_100_000, out=io.StringIO()), 1)
            self.assertEqual(self.read_metrics(textfile)["arcforge_console_pg_backup_newest_timestamp_seconds"], 0)
            self.assertEqual(len(calls), 1)

    def test_watch_writes_the_newest_copy_before_the_restore_test(self):
        with tempfile.TemporaryDirectory() as work:
            textfile = str(Path(work) / "console_pg_backup.prom")
            seen = []

            def call(method, path, body=None):
                if path == "/api/runner/pg/backups":
                    return {"backups": [self.LINE]}
                seen.append(self.read_metrics(textfile))
                raise m.Refused("the runner API did not answer /api/runner/pg/restore")
            self.assertEqual(m.pg_watch(call, textfile, now=1_800_000_100, out=io.StringIO()), 1)
            self.assertEqual(seen[0]["arcforge_console_pg_backup_newest_timestamp_seconds"], 1_800_000_000)

    def test_a_good_night_is_never_older_than_the_copy_alert(self):
        # Review C1 of #1919: the worst age of a good night's copy when the
        # check writes it (timer time + its delay + the run limit, with the
        # day before's copy still in the file) is below the 26-hour rule.
        import re as regex
        timer = (PATH.parent / "platform-console-pg-watch.timer").read_text()
        unit = (PATH.parent / "platform-console-pg-watch.service").read_text()
        rules = (PATH.parents[4] / "tofu/grafana/console-backups.tf").read_text()
        source = (PATH.parents[4] / "ui/worker/pg/backup.ts").read_text()
        cron = regex.search(r"BACKUP_CRON = '([0-9]+) ([0-9]+) \* \* \*'", source)
        at = regex.search(r"OnCalendar=\*-\*-\* ([0-9]{2}):([0-9]{2}):00 UTC", timer)
        delay = int(regex.search(r"RandomizedDelaySec=([0-9]+)min", timer)[1]) * 60
        limit = int(regex.search(r"TimeoutStartSec=([0-9]+)min", unit)[1]) * 60
        alert = int(regex.search(r"arcforge_console_pg_backup_newest_timestamp_seconds[^\n]*> bool ([0-9]+)", rules)[1])
        copy = int(cron[2]) * 3600 + int(cron[1]) * 60
        check = int(at[1]) * 3600 + int(at[2]) * 60
        self.assertGreater(check, copy)
        worst = 86400 + (check - copy) + delay + limit
        self.assertLess(worst + 1800, alert)  # 30 min to spare for the scrape and the rule evaluation

    def test_watch_writes_nothing_while_the_copy_is_off(self):
        with tempfile.TemporaryDirectory() as work:
            textfile = Path(work) / "console_pg_backup.prom"
            call, _ = self.fake({"/api/runner/pg/backups": m.Refused("the runner API answered 404 to /api/runner/pg/backups")})
            self.assertEqual(m.pg_watch(call, str(textfile), out=io.StringIO()), 0)
            self.assertFalse(textfile.exists())
            call, _ = self.fake({"/api/runner/pg/backups": m.Refused("the runner API answered 500 to /api/runner/pg/backups")})
            with self.assertRaises(m.Refused):
                m.pg_watch(call, str(textfile), out=io.StringIO())

    KEY = "A" * 43 + "="  # synthetic

    def key_job(self, outputs, held):
        writes = []

        @contextlib.contextmanager
        def openbao():
            def request(method, path, body=None, missing=False):
                if method == "GET":
                    return held
                writes.append((method, path, body))
            yield request
        owner = types.SimpleNamespace(openbao=openbao, kv_data=lambda answer: answer["data"]["data"])
        run = lambda argv, **kwargs: types.SimpleNamespace(returncode=0, stdout=json.dumps(outputs).encode())
        out = io.StringIO()
        with patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(out):
            code = m.pg_backup_key("/src", {}, owner)
        return code, writes, out.getvalue()

    def test_backup_key_is_kept_in_openbao_once_and_never_printed(self):
        kid = m.key_id(self.KEY)
        self.assertRegex(kid, r"^[0-9a-f]{16}$")
        code, writes, out = self.key_job({"console_pg_backup_key": {"value": self.KEY}}, None)
        self.assertEqual(code, 0)
        self.assertEqual(writes, [("POST", "secret/data/console/pg-backup-key", {"data": {"key": self.KEY, "key_id": kid}})])
        self.assertIn(kid, out)
        self.assertNotIn(self.KEY, out)
        code, writes, out = self.key_job({"console_pg_backup_key": {"value": self.KEY}}, {"data": {"data": {"key": self.KEY}}})
        self.assertEqual((code, writes), (0, []))
        self.assertIn("already holds", out)
        # A rotated key is a new version in OpenBao; the old version stays.
        _, writes, _ = self.key_job({"console_pg_backup_key": {"value": "B" * 43 + "="}}, {"data": {"data": {"key": self.KEY}}})
        self.assertEqual(len(writes), 1)

    def test_backup_key_refuses_a_stack_with_no_key_before_any_write(self):
        for outputs in ({}, {"console_pg_backup_key": {"value": None}}, {"console_pg_backup_key": {"value": "short"}}):
            with self.subTest(outputs=outputs), self.assertRaises(m.Refused):
                self.key_job(outputs, None)

    def test_the_key_id_and_the_timer_match_the_worker_and_the_role(self):
        source = (PATH.parents[4] / "ui/worker/pg/backup.ts").read_text()
        self.assertIn("`console-pg-backup:${base64 ?? ''}`", source)
        self.assertIn(".slice(0, 8)", source)  # 8 bytes = the 16 hex of key_id
        unit = (PATH.parent / "platform-console-pg-watch.service").read_text()
        self.assertIn("ExecStart=/usr/local/sbin/platform-console pg-watch main\n", unit)
        self.assertIn("ConditionPathExists=" + m.RUNNER_API_TOKEN + "\n", unit)
        self.assertIn("ConditionPathIsDirectory=" + os.path.dirname(m.PG_WATCH_TEXTFILE) + "\n", unit)
        self.assertIn("ansible.builtin.include_tasks: console-pg-watch.yml\n", (PATH.parents[1] / "tasks/main.yml").read_text())
        # A first install in check mode only predicts the timer, so it is not started then.
        tasks = (PATH.parents[1] / "tasks/console-pg-watch.yml").read_text()
        self.assertIn("when: not (ansible_check_mode and platform_console_pg_watch_units is changed)", tasks)

    def test_stamp_args_and_the_watch_mode_parse_and_odd_ones_never_load_owner(self):
        with patch.object(m.importlib.machinery, "SourceFileLoader") as load:
            for argv in (["pg-restore-test", "20261126", "main"], ["pg-restore", "../x", "main"],
                         ["pg-backups", "20261126T163000Z", "main"], ["pg-restore-test", "20261126T163000Z", "dev"]):
                with self.subTest(argv=argv), self.assertRaises(SystemExit):
                    m.main(argv)
            load.assert_not_called()


if __name__ == "__main__":
    unittest.main()
