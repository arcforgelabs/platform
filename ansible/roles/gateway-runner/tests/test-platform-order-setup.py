#!/usr/bin/python3 -I
"""Offline tests for platform-order-setup (#1166). No credentials, sudo or provider.

Gate: the job takes one fixed mode and one full main SHA (and, for the
backup key, one box ID), runs only as root, takes its locks and resolves the
commit on main before its dispatch. vultr-keys places two identities only,
after a dry run of both. state-buckets applies only a saved plan that makes
the named state buckets, and always ends its 1 hour token. No job writes over
a key file. Only the process boundary (subprocess) is replaced.
"""
import contextlib
import copy
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch

FILES = Path(__file__).resolve().parents[1] / "files"
loader = importlib.machinery.SourceFileLoader("order_setup", str(FILES / "platform-order-setup"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)
SHA = "b" * 40


class Job(unittest.TestCase):
    def test_unsafe_inputs_and_nonroot_never_load_owner(self):
        with patch.object(m.importlib.machinery, "SourceFileLoader") as load:
            for argv in ([], ["vultr-keys"], ["vultr-keys", "main"], ["vultr-keys", SHA, "--only"], ["vultr-keys", SHA[:-1]],
                         ["vultr-keys", "B" * 40], ["vultr-keys", SHA + ";id"], ["place-key", SHA], ["apply", SHA],
                         ["--dry-run", SHA], ["vultr-keys", SHA + "\n"], ["state-buckets", SHA, "stripe"],
                         ["stripe-state-key", "tofu/other", SHA], ["backup-key", SHA], ["backup-key", "c0test", "main"],
                         ["backup-key", "../c0test", SHA], ["backup-key", "C0TEST", SHA], ["backup-key", "c0tes", SHA],
                         ["backup-key", "c0test", SHA, "--allow-ip"], ["vultr-keys", "c0test", SHA]):
                with self.subTest(argv=argv), self.assertRaises(SystemExit):
                    m.main(argv)
            with patch.object(m.os, "geteuid", return_value=1000), self.assertRaises(SystemExit):
                m.main(["vultr-keys", SHA])
            load.assert_not_called()

    def test_locks_and_main_ancestry_precede_the_fixed_dispatch(self):
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config.json"
            config.write_text(json.dumps({"repo": "arcforgelabs/platform"}))
            seen, ran = [], []
            rs = types.SimpleNamespace(CONFIG=str(config), LIBEXEC="/installed", PATH="/fixed/bin", ROLE_LOCK="gateway-role")
            rs.host_lock = lambda name, shared=False: (seen.append((name, shared)) or 9)
            tt = types.SimpleNamespace(installation_token=lambda permissions: "private-token", github=object())
            ps = types.SimpleNamespace(tarball=lambda *args: contextlib.nullcontext(io.BytesIO()))
            rs.load = lambda name, path: tt if name == "platform_github_token" else ps
            rs.resolve = lambda github, repo, token, ref: ref
            rs.unpack = lambda stream, dest, tops: Path(dest, "SOURCE").write_text(tops[0])
            fake_loader = types.SimpleNamespace(name="test_owner", exec_module=lambda module: module.__dict__.update(rs.__dict__))
            fake_spec = importlib.util.spec_from_loader("test_owner", loader=None)
            temporary_directory = tempfile.TemporaryDirectory

            def run(cmd, **kwargs):
                self.assertEqual(seen, [("order-setup", False), ("gateway-role", True)])
                self.assertEqual(cmd[0], m.VULTR_PLACE_KEYS)
                self.assertIn("arcforgelabs-platform-" + SHA, Path(kwargs["cwd"], "SOURCE").read_text())
                self.assertEqual(kwargs["env"], {"PATH": "/fixed/bin", "HOME": "/root", "LANG": "C.UTF-8"})
                self.assertNotIn("private-token", str(kwargs))
                ran.append(cmd[1:])
                return types.SimpleNamespace(returncode=0)
            with patch.object(m.os, "geteuid", return_value=0), patch.object(m.importlib.machinery, "SourceFileLoader", return_value=fake_loader), \
                 patch.object(m.importlib.util, "spec_from_loader", return_value=fake_spec), \
                 patch.object(m.tempfile, "TemporaryDirectory", side_effect=lambda **kw: temporary_directory(dir=work)), \
                 patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()) as out, \
                 contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(m.main(["vultr-keys", SHA]), 0)
                # Both dry runs come before the first write; no other identity and no --to.
                self.assertEqual(ran, [["--dry-run", "--only", "customers-read"], ["--dry-run", "--only", "customers"],
                                       ["--only", "customers-read"], ["--only", "customers"]])
                self.assertIn("plan and apply keys are placed", out.getvalue())
                rs.resolve = lambda *args: (_ for _ in ()).throw(ValueError("off-main"))
                ran.clear()
                with self.assertRaisesRegex(ValueError, "off-main"):
                    m.main(["vultr-keys", "c" * 40])
                self.assertEqual(ran, [])

    def test_an_unknown_error_prints_its_type_only_and_a_refusal_prints_our_text(self):
        for error, text in ((ValueError("synthetic-private"), "platform-order-setup stopped: ValueError"),
                            (json.JSONDecodeError("synthetic-private", "synthetic-private", 0), "platform-order-setup stopped: JSONDecodeError"),
                            (m.Refused("tofu plan stopped"), "platform-order-setup refused: tofu plan stopped"),
                            (m.Stopped(3), "platform-order-setup refused: an attended mint or revoke stopped; reconcile before a new run")):
            with self.subTest(error=type(error).__name__), patch.object(m, "main", side_effect=error), \
                 self.assertRaises(SystemExit) as stop:
                m.guarded(["state-buckets", SHA])
            self.assertEqual(stop.exception.code, text)
            if not isinstance(error, m.Refused):
                self.assertTrue(stop.exception.__suppress_context__)  # no traceback chain with the first error's text
        source = (FILES / "platform-order-setup").read_text()
        self.assertTrue(source.endswith('\nif __name__ == "__main__":\n    sys.exit(guarded(sys.argv[1:]))\n'))
        self.assertEqual([(m.Stopped(code).maybe_made) for code in (1, 2, 3, -9)], [False, False, True, True])

    def test_a_refused_dry_run_stops_before_any_write(self):
        ran = []

        def run(cmd, **kwargs):
            ran.append(cmd[1:])
            return types.SimpleNamespace(returncode=1 if cmd[1:] == ["--dry-run", "--only", "customers"] else 0)
        with patch.object(m, "RS", types.SimpleNamespace(PATH="/fixed/bin")), \
             patch.object(m.subprocess, "run", side_effect=run), self.assertRaises(m.Refused):
            m.vultr_keys("/trusted")
        self.assertEqual(ran, [["--dry-run", "--only", "customers-read"], ["--dry-run", "--only", "customers"]])

    def test_the_identities_are_the_customers_keys_of_the_stack(self):
        text = (FILES.parents[3] / "tofu/vultr-identities/variables.tf").read_text()
        for identity, env_file in (("customers-read", "plan/customers.env"), ("customers", "apply/customers.env")):
            block = re.search(r"\n    " + re.escape(identity) + r" = \{(.*?)\n    \}", text, re.DOTALL)
            self.assertIsNotNone(block, identity)
            self.assertIn('"' + env_file + '"', block[1])
        self.assertEqual(m.VULTR_IDENTITIES, ("customers-read", "customers"))


class Install(unittest.TestCase):
    def test_the_box_id_and_the_backup_file_are_the_order_runner_s(self):
        runner = (FILES / "platform-order-runner").read_text()
        self.assertIn('BOX_ID = re.compile(r"' + m.BOX_ID.pattern + '")', runner)
        self.assertIn('BACKUP_ENV = "' + m.BACKUP_ENV + '"', runner)
        for path, joint in ((FILES / "platform-operator-command", "-("), (FILES.parents[3] / "scripts/gateway/operator-client.py", "-"),
                            (FILES.parent / "templates/openclaw-operator-sudoers.j2", " ")):
            self.assertIn("backup-key" + joint + m.BOX_ID.pattern, path.read_text())
        self.assertIn(m.GATEWAY_IP, (FILES.parent / "defaults/main.yml").read_text())

    def test_the_role_installs_the_job_and_only_arc_gets_fixed_modes_at_a_full_sha(self):
        defaults = (FILES.parent / "defaults/main.yml").read_text()
        self.assertIn("  - src: ansible/roles/gateway-runner/files/platform-order-setup\n    dest: platform-order-setup\n", defaults)
        from jinja2 import Template
        template = Template((FILES.parent / "templates/openclaw-operator-sudoers.j2").read_text())
        good = {"platform-console": ("migrate " + SHA, "stripe-values " + SHA, "runner-token " + SHA),
                "platform-order-setup": ("vultr-keys " + SHA, "stripe-state-key " + SHA, "state-buckets " + SHA,
                                         "stripe-state-keys " + SHA, "backup-key c0test " + SHA, "backup-key b9zzzz " + SHA)}
        bad = ("migrate main", "migrate " + SHA + " --sql", "apply " + SHA, "state-key " + SHA, "vultr-keys main",
               "vultr-keys " + SHA + " --only customers", "vultr-keys " + SHA[:-1], "runner-token " + "B" * 40,
               "backup-key " + SHA, "backup-key c0test main", "backup-key ../c0test " + SHA, "backup-key c0test " + SHA + " --any-ip",
               "state-buckets " + SHA + " stripe", "bootstrap " + SHA, "vultr-keys c0test " + SHA)
        for account in ("arc-operator", "aegis-operator"):
            text = template.render(ansible_managed="fixture", platform_cert_operator={"account": account})
            for owner, admitted in good.items():
                rules = [line.split(owner + " ", 1)[1] for line in text.splitlines() if "NOPASSWD: /usr/local/sbin/" + owner + " " in line]
                for rule in rules:  # sudo reads a rule as a pattern only with both anchors
                    self.assertRegex(rule, r"^\^[^^$]+\$$")
                self.assertEqual(len(rules), {"platform-console": 1, "platform-order-setup": 2}[owner] if account == "arc-operator" else 0)
                for args in (*good["platform-console"], *good["platform-order-setup"], *bad):
                    got = any(re.fullmatch(rule.strip("^$"), args) for rule in rules)
                    with self.subTest(account=account, owner=owner, args=args):
                        self.assertEqual(got, account == "arc-operator" and args in admitted)
            # Never the general tools: no platform-tofu, place-key or mint script for this account.
            for general in ("platform-tofu", "place-key", "vultr-place-keys", "mint-token", "platform-order-runner"):
                self.assertNotIn("/usr/local/sbin/" + general + " ", text)
                self.assertFalse(text.rstrip().endswith("/usr/local/sbin/" + general))


def bucket(stack, **after):
    return {"address": 'cloudflare_r2_bucket.state["' + stack + '"]', "mode": "managed", "change": {
        "actions": ["create"], "after": {"account_id": "fdc03af65091401927c0557d895df743",
                                         "name": "arcforge-platform-tfstate-" + stack, "location": "oc",
                                         "storage_class": "Standard", **after}}}


def plan(*rows):
    return {"resource_changes": [copy.deepcopy(row) for row in rows]}


class PlanGate(unittest.TestCase):
    def test_only_creates_of_the_named_state_buckets_are_admitted(self):
        self.assertEqual(m.planned_buckets(plan(bucket("stripe"), bucket("clawrouter-access"))), ["clawrouter-access", "stripe"])
        self.assertEqual(m.planned_buckets(plan(bucket("stripe"))), ["stripe"])
        quiet = [{"address": "cloudflare_r2_bucket.deploy_log", "change": {"actions": ["no-op"]}},
                 {"address": "data.cloudflare_zone.this", "mode": "data", "change": {"actions": ["read"]}}]
        self.assertEqual(m.planned_buckets(plan(*quiet)), [])
        bad = []
        for actions in (["update"], ["delete"], ["create", "delete"], ["delete", "create"], ["forget"]):
            row = bucket("stripe"); row["change"]["actions"] = actions; bad.append(plan(row))
        for other in (bucket("gateway-widgets"), bucket("console"), bucket("../stripe"),
                      {"address": "cloudflare_dns_record.chat", "change": {"actions": ["create"], "after": {}}},
                      {"address": "cloudflare_r2_bucket_lock.deploy_log", "change": {"actions": ["update"], "after": {}}},
                      {"address": "data.cloudflare_zone.this", "mode": "managed", "change": {"actions": ["read"]}}):
            bad.append(plan(other))
            bad.append(plan(bucket("stripe"), other))
        row = bucket("stripe"); row["previous_address"] = "cloudflare_r2_bucket.old"; bad.append(plan(row))
        row = bucket("stripe"); row["change"]["importing"] = {"id": "other"}; bad.append(plan(row))
        for change in ({"name": "arcforge-platform-tfstate-console"}, {"account_id": "0" * 32}, {"location": "enam"},
                       {"storage_class": "InfrequentAccess"}):
            bad.append(plan(bucket("stripe", **change)))
        bad += [plan(bucket("stripe"), bucket("stripe")), {**plan(bucket("stripe")), "errored": True},
                {**plan(bucket("stripe")), "deferred_changes": [{"reason": "x"}]}]
        for one in bad:
            with self.subTest(plan=one), self.assertRaises(m.Refused):
                m.planned_buckets(one)

    def test_platform_tofu_admits_only_the_four_fixed_bootstrap_commands(self):
        text = (FILES / "platform-tofu").read_text()
        fn = text[text.index("# >>> order-setup-args"):text.index("# <<< order-setup-args")]
        exclude = "-exclude=" + m.EXCLUDE
        good = [("init", "-input=false", "-lockfile=readonly", "-no-color"),
                ("plan", "-input=false", "-no-color", exclude, "-out=" + m.PLAN),
                ("show", "-json", m.PLAN), ("apply", "-input=false", "-no-color", m.PLAN)]
        bad = [("plan", "-input=false", "-no-color", "-out=" + m.PLAN),
               ("plan", "-input=false", "-no-color", '-exclude=cloudflare_r2_bucket.state["stripe"]', "-out=" + m.PLAN),
               ("plan", "-input=false", "-no-color", exclude, "-out=" + m.PLAN, "-destroy"),
               ("plan", "-input=false", "-no-color", exclude + " -destroy", "-out=" + m.PLAN),
               ("apply", "-input=false", "-no-color", "-auto-approve"), ("apply", "-input=false", "-no-color", "/tmp/" + m.PLAN),
               ("apply", "-input=false", "-no-color", m.PLAN, "-target=x"), ("destroy", "-auto-approve"),
               ("state", "rm", "x"), ("import", "a", "b"), ("output", "-json")]
        for stack in ("tofu/bootstrap", "tofu/stripe", "tofu/gateway-widgets", "tofu/customers", "tofu/bootstrap/../stripe"):
            for workspace in ("", "box-c0test"):
                for args in good + bad:
                    done = subprocess.run(["bash", "-c", fn + 'workspace="$1"; shift; order_setup_args "$@"', "x", workspace, stack, *args])
                    with self.subTest(stack=stack, workspace=workspace, args=args):
                        self.assertEqual(done.returncode == 0, stack == "tofu/bootstrap" and not workspace and args in good)
        # The job's own key file, and only for this job's bootstrap run.
        self.assertIn('[ "${PLATFORM_TOFU_JOB:-}" = order-setup ] && [ "$2" = bootstrap ]; then\n    file="$SECRETS/order-setup-job/bootstrap.env"', text)
        self.assertIn('[ "${PLATFORM_TOFU_JOB:-}" = order-setup ] && [ "$(id -u)" = 0 ] && [ "$order_setup_ok" = 1 ]', text)
        # The flag is set in one place only, and only after the fixed command check passed.
        self.assertEqual(re.findall(r"order_setup_ok=\S+", text), ["order_setup_ok=0", "order_setup_ok=1"])
        gate = text[text.index('  if [ "${PLATFORM_TOFU_JOB:-}" = order-setup ]; then\n'):text.index("order_setup_ok=1")]
        self.assertTrue(gate.startswith('  if [ "${PLATFORM_TOFU_JOB:-}" = order-setup ]; then\n'
                                        '    order_setup_args "$@" || die "fixed order set-up command refused"\n'))
        self.assertNotIn("\n  fi", gate)


CIPHER = b"passphrase: ENC[AES256_GCM,data:synthetic,type:str]\nsops:\n    age:\n        - recipient: age1synthetic\n    mac: ENC[AES256_GCM,data:synthetic,type:str]\n"


class Custody(unittest.TestCase):
    """Real files in a private folder; mint-token and platform-tofu are the replaced boundary."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ("plan", "apply", "keys", "customers", "tree"):
            (self.root / name).mkdir(mode=0o700)
        for name, value in (("SECRETS", self.root), ("JOB", self.root / "order-setup-job"),
                            ("STATE_KEY", self.root / "keys/stripe.sops.yaml"),
                            ("BACKUP_ENV", str(self.root / "customers/{box}-backup.env")),
                            ("RS", types.SimpleNamespace(PATH="/fixed/bin"))):
            p = patch.object(m, name, value); p.start(); self.addCleanup(p.stop)
        self.minted, self.runs, self.stop, self.plans, self.pid = [], [], set(), [], 4000
        self.tokens, self.codes = set(), {}  # the names that exist at the provider; a set exit code per action

    def popen(self, argv, **kwargs):
        """mint-token --job-approval: writes its env file or fails, as the real one does."""
        self.assertEqual(argv[:2], [m.MINT, "--job-approval"])
        self.assertEqual((kwargs["stdin"], kwargs["stdout"], kwargs["stderr"]), (subprocess.DEVNULL,) * 3)
        self.assertEqual(kwargs["env"], {"PATH": "/fixed/bin", "LANG": "C.UTF-8"})
        action, name = argv[2], argv[3]
        self.minted.append(argv[2:])
        # The real exit rules: 1 = stopped before the token request (or the
        # token was deleted again), 3 = the token can exist with no file.
        code = self.codes.get(action, 1 if action in self.stop else 0)
        if action == "mint" and code in (0, 3, -9):
            self.tokens.add(name)
        if action == "mint" and not code:
            target = Path(argv[argv.index("--env-file") + 1])
            self.assertFalse(target.exists())
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.write(fd, b"AWS_ACCESS_KEY_ID=synthetic-id\nAWS_SECRET_ACCESS_KEY=synthetic-private\n"); os.close(fd)
        if action == "revoke" and not code:
            if name in self.tokens:
                self.tokens.discard(name)
            elif "--missing-ok" not in argv:
                code = 1  # "no token named ...; nothing deleted"
        self.pid += 1
        return types.SimpleNamespace(pid=self.pid, wait=lambda: code)

    def run_tofu(self, argv, **kwargs):
        self.runs.append(argv[1:])
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        # tofu prints provider text; it must never reach the job log.
        self.assertEqual((kwargs["stdout"], kwargs["stderr"]), (subprocess.PIPE, subprocess.DEVNULL))
        self.assertNotIn("TF_CLI_ARGS", kwargs["env"])
        if argv[1] == "new-state-key":
            return subprocess.CompletedProcess(argv, 0, stdout=CIPHER)
        if argv[1] == "output":
            return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(self.outputs).encode())
        self.assertEqual(kwargs["env"]["PLATFORM_TOFU_JOB"], "order-setup")
        self.assertEqual(argv[1:3], ["tofu", "tofu/bootstrap"])
        if argv[3] == "apply":
            self.assertTrue((m.JOB / "bootstrap.env").exists())  # the key is there only while the job runs
        out = json.dumps(self.plans.pop(0)).encode() if argv[3] == "show" else b""
        return subprocess.CompletedProcess(argv, 1 if argv[3] in self.stop else 0, stdout=out)

    def job(self, fn, *args):
        with patch.object(m.subprocess, "Popen", side_effect=self.popen), patch.object(m.subprocess, "run", side_effect=self.run_tofu), \
             contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            try:
                return fn(*args)
            finally:
                self.out, self.err = out.getvalue(), err.getvalue()
                self.assertNotIn("synthetic-private", self.out + self.err)

    def test_the_state_key_is_made_once_and_a_second_run_gives_the_same_ciphertext(self):
        first = self.job(m.stripe_state_key, self.root / "tree")
        self.assertEqual(first, CIPHER)
        self.assertEqual(self.job(m.stripe_state_key, self.root / "tree"), first)
        self.assertEqual(self.runs, [["new-state-key", "tofu/stripe"]])
        m.exclusive(m.STATE_KEY, first)  # the role installed the reviewed file
        self.assertEqual(self.job(m.stripe_state_key, self.root / "tree"), first)
        self.assertEqual(len(self.runs), 1)
        m.STATE_KEY.write_bytes(CIPHER.replace(b"synthetic", b"another"))
        with self.assertRaisesRegex(m.Refused, "differ"):
            self.job(m.stripe_state_key, self.root / "tree")

    def test_the_state_key_job_never_makes_a_second_key_or_prints_plain_text(self):
        (self.root / "tree/secrets/tofu-state").mkdir(parents=True)
        (self.root / "tree/secrets/tofu-state/stripe.sops.yaml").write_bytes(CIPHER)
        with self.assertRaisesRegex(m.Refused, "role run"):
            self.job(m.stripe_state_key, self.root / "tree")
        self.assertEqual(self.runs, [])
        for bad in (b"", b"passphrase: plain-text-key\nsops:\n    mac: ENC[AES256_GCM,x]\n", b"passphrase: ENC[AES256_GCM,x]\n",
                    CIPHER + b"other: plain\n"):
            with self.subTest(bad=bad), self.assertRaises(m.Refused):
                m.ciphertext(bad)
        # A run that stopped after the reserve: the empty kept file stops the next run.
        m.custody(); m.exclusive(m.JOB / "stripe-state-key.sops.yaml", b"")
        (self.root / "tree/secrets/tofu-state/stripe.sops.yaml").unlink()
        with self.assertRaisesRegex(m.Refused, "never make a second key"):
            self.job(m.stripe_state_key, self.root / "tree")
        self.assertEqual(self.runs, [])

    def test_state_buckets_checks_the_plan_applies_it_and_always_ends_its_token(self):
        self.plans = [plan(bucket("stripe"), bucket("clawrouter-access")), plan()]
        self.job(m.state_buckets, self.root / "tree")
        exclude = "-exclude=" + m.EXCLUDE
        self.assertEqual([r[2:] for r in self.runs], [
            ["init", "-input=false", "-lockfile=readonly", "-no-color"],
            ["plan", "-input=false", "-no-color", exclude, "-out=order-setup.tfplan"], ["show", "-json", "order-setup.tfplan"],
            ["apply", "-input=false", "-no-color", "order-setup.tfplan"],
            ["plan", "-input=false", "-no-color", exclude, "-out=order-setup.tfplan"], ["show", "-json", "order-setup.tfplan"]])
        mint, revoke = self.minted
        name = mint[1]
        self.assertRegex(name, r"^platform-1166-bootstrap-[0-9a-f]{32}$")
        self.assertEqual(mint, ["mint", name, "--perm", "Workers R2 Storage Write", "--ttl", "1h", "--allow-ip", "194.195.127.214/32",
                                "--env-file", str(m.JOB / "bootstrap.env"), "--fields", "cf,s3"])
        self.assertEqual(revoke, ["revoke", name, "--only-ip", "194.195.127.214/32", "--missing-ok"])
        self.assertEqual(json.loads(self.out), {"stack": "tofu/bootstrap", "made": ["clawrouter-access", "stripe"], "applied": True})
        self.assertEqual(sorted(p.name for p in m.JOB.iterdir()), [])
        self.assertEqual(self.tokens, set())
        self.assertRegex(self.err, r"approval process 4001\n.*approval process 4002\n")

    def test_state_buckets_with_nothing_to_make_applies_nothing(self):
        self.plans = [plan()]
        self.job(m.state_buckets, self.root / "tree")
        self.assertNotIn("apply", [r[2] for r in self.runs])
        self.assertEqual(json.loads(self.out), {"stack": "tofu/bootstrap", "made": [], "applied": False})
        self.assertEqual([c[0] for c in self.minted], ["mint", "revoke"])
        self.assertEqual(list(m.JOB.iterdir()), [])

    def test_a_refused_plan_or_a_stopped_tofu_applies_nothing_and_still_ends_the_token(self):
        for plans, fail in (([plan(bucket("stripe"), bucket("gateway-widgets"))], set()), ([plan(bucket("console"))], set()),
                            ([], {"plan"}), ([], {"init"}), ([plan(bucket("stripe")), plan(bucket("stripe"))], set())):
            applies = len(plans) == 2  # only the case whose second plan is not empty reaches the apply
            self.plans, self.stop, self.runs, self.minted = plans, fail, [], []
            with self.subTest(plans=plans, fail=fail), self.assertRaises(m.Refused):
                self.job(m.state_buckets, self.root / "tree")
            self.assertEqual("apply" in [r[2] for r in self.runs], applies)
            self.assertEqual([c[0] for c in self.minted], ["mint", "revoke"])
            self.assertEqual((list(m.JOB.iterdir()), self.tokens), ([], set()))  # the token is ended: the job can run again
            # A stop after the apply still says what was made; a stop before it prints no receipt.
            self.assertEqual(self.out, json.dumps({"stack": "tofu/bootstrap", "made": ["stripe"], "applied": True}) + "\n" if applies else "")

    def test_a_mint_that_was_not_approved_leaves_nothing_and_asks_no_revoke(self):
        self.stop = {"mint"}
        with self.assertRaises(m.Refused):
            self.job(m.state_buckets, self.root / "tree")
        self.assertEqual([c[0] for c in self.minted], ["mint"])
        self.assertEqual((self.runs, list(m.JOB.iterdir())), ([], []))
        # Exit 2 (bad arguments) is also before the token request; the next run starts clean.
        self.stop, self.codes, self.minted, self.plans = set(), {"mint": 2}, [], []
        with self.assertRaises(m.Refused):
            self.job(m.state_buckets, self.root / "tree")
        self.assertEqual((self.runs, list(m.JOB.iterdir()), self.tokens), ([], [], set()))
        self.codes, self.minted, self.plans = {}, [], [plan()]
        self.job(m.state_buckets, self.root / "tree")
        self.assertEqual([c[0] for c in self.minted], ["mint", "revoke"])

    def test_a_mint_that_may_have_made_the_token_keeps_the_marker_and_the_next_run_ends_it(self):
        for code in (3, -9, 70):  # mint-token's MAYBE_MADE, a kill, an unknown code
            self.codes, self.minted, self.runs, self.tokens = {"mint": code}, [], [], set()
            with self.subTest(code=code):
                with self.assertRaises(m.Refused):
                    self.job(m.state_buckets, self.root / "tree")
                name = self.minted[0][1]
                self.assertEqual([p.name for p in m.JOB.iterdir()], ["state-buckets.pending"])  # no key file was written
                self.assertIn("may exist with no key file; the next run ends it", self.err)
                self.assertEqual(self.runs, [])
                self.codes, self.minted = {}, []
                with self.assertRaisesRegex(m.Refused, "nothing else ran"):
                    self.job(m.state_buckets, self.root / "tree")
                self.assertEqual((self.minted, self.runs, list(m.JOB.iterdir()), self.tokens), ([["revoke", name, "--only-ip", "194.195.127.214/32", "--missing-ok"]], [], [], set()))

    def test_a_marker_with_no_token_is_cleared_by_one_approved_revoke(self):
        # A run that was killed between its marker and its mint, or after its revoke.
        name = "platform-1166-bootstrap-" + "a" * 32
        m.custody(); m.exclusive(m.JOB / "state-buckets.pending", json.dumps({"token": name, "ttl": "1h"}).encode())
        with self.assertRaisesRegex(m.Refused, "nothing else ran"):
            self.job(m.state_buckets, self.root / "tree")
        self.assertEqual((self.minted, self.runs, list(m.JOB.iterdir())), ([["revoke", name, "--only-ip", "194.195.127.214/32", "--missing-ok"]], [], []))
        self.minted, self.plans = [], [plan(bucket("stripe")), plan()]
        self.job(m.state_buckets, self.root / "tree")  # the job is not blocked
        self.assertEqual([c[0] for c in self.minted], ["mint", "revoke"])
        self.assertEqual(json.loads(self.out)["made"], ["stripe"])

    def test_a_damaged_marker_holds_no_token_and_the_run_goes_on(self):
        for damaged in (b"", b'{"token": "platform-1166-boot', b"[]", b"null"):
            m.custody(); m.exclusive(m.JOB / "state-buckets.pending", damaged)
            self.minted, self.runs, self.plans = [], [], [plan()]
            with self.subTest(damaged=damaged):
                self.job(m.state_buckets, self.root / "tree")
                self.assertEqual([c[0] for c in self.minted], ["mint", "revoke"])
                self.assertEqual(list(m.JOB.iterdir()), [])
        # A marker that is not root-only is never trusted and never removed.
        m.exclusive(m.JOB / "state-buckets.pending", b"")
        os.chmod(m.JOB / "state-buckets.pending", 0o640)
        self.minted = []
        with self.assertRaisesRegex(m.Refused, "not a root-only file"):
            self.job(m.state_buckets, self.root / "tree")
        self.assertEqual((self.minted, [p.name for p in m.JOB.iterdir()]), ([], ["state-buckets.pending"]))

    def test_a_custody_file_must_be_a_plain_file_of_this_user_closed_to_all_others(self):
        path = self.root / "keys/held"
        m.exclusive(path, b"held")
        self.assertEqual((m.private(path), path.stat().st_mode & 0o777), (b"held", 0o600))
        for mode in (0o640, 0o604, 0o660, 0o644, 0o610, 0o601):
            os.chmod(path, mode)
            with self.subTest(mode=oct(mode)), self.assertRaises(m.Refused):
                m.private(path)
        os.chmod(path, 0o600)
        with patch.object(m.os, "geteuid", return_value=os.geteuid() + 1), self.assertRaises(m.Refused):
            m.private(path)  # another owner
        link = self.root / "keys/link"
        link.symlink_to(path)
        with self.assertRaises(OSError):
            m.private(link)
        with self.assertRaises(FileExistsError):
            m.exclusive(path, b"again")  # never writes over a file

    def test_a_revoke_that_fails_keeps_the_marker_and_the_next_run_does_only_the_revoke(self):
        self.plans, self.stop = [plan(bucket("stripe")), plan()], {"revoke"}
        with self.assertRaises(m.Refused):
            self.job(m.state_buckets, self.root / "tree")
        name = self.minted[0][1]
        self.assertEqual([p.name for p in m.JOB.iterdir()], ["state-buckets.pending"])  # the key file is gone
        self.assertEqual(json.loads((m.JOB / "state-buckets.pending").read_text()), {"token": name, "ttl": "1h"})
        self.assertEqual(json.loads(self.out), {"stack": "tofu/bootstrap", "made": ["stripe"], "applied": True})  # not hidden by the stop
        self.runs, self.minted = [], []
        with self.assertRaises(m.Refused):  # still not approved: nothing else runs
            self.job(m.state_buckets, self.root / "tree")
        self.assertEqual((self.minted, self.runs), ([["revoke", name, "--only-ip", "194.195.127.214/32", "--missing-ok"]], []))
        self.stop, self.minted = set(), []
        with self.assertRaisesRegex(m.Refused, "now revoked; nothing else ran"):
            self.job(m.state_buckets, self.root / "tree")
        self.assertEqual((self.minted, self.runs, list(m.JOB.iterdir())), ([["revoke", name, "--only-ip", "194.195.127.214/32", "--missing-ok"]], [], []))
        (m.JOB / "state-buckets.pending").write_text(json.dumps({"token": "platform-bootstrap-apply"}))
        os.chmod(m.JOB / "state-buckets.pending", 0o600)
        self.minted = []
        with self.assertRaisesRegex(m.Refused, "names no token of this job"):
            self.job(m.state_buckets, self.root / "tree")
        self.assertEqual(self.minted, [])

    def test_stripe_state_keys_mints_only_a_missing_file_and_never_adds_to_one(self):
        self.job(m.stripe_state_keys)
        self.assertEqual(self.minted, [
            ["mint", "platform-stripe-" + kind + "-state", "--perm", "Workers R2 Storage Bucket Item " + right,
             "--bucket", "arcforge-platform-tfstate-stripe", "--ttl", "90d", "--allow-ip", "194.195.127.214/32",
             "--env-file", str(self.root / kind / "stripe.env"), "--fields", "s3"]
            for kind, right in (("plan", "Read"), ("apply", "Write"))])
        self.minted = []
        self.job(m.stripe_state_keys)  # both are there: no mint
        self.assertEqual(self.minted, [])
        (self.root / "apply/stripe.env").unlink()
        self.job(m.stripe_state_keys)  # a run that stopped after the first key goes on
        self.assertEqual([c[1] for c in self.minted], ["platform-stripe-apply-state"])
        (self.root / "plan/stripe.env").write_text("TF_VAR_stripe_api_key=rk_live_synthetic-private\n")
        os.chmod(self.root / "plan/stripe.env", 0o600)
        self.minted = []
        with self.assertRaisesRegex(m.Refused, "never adds to a file"):
            self.job(m.stripe_state_keys)
        self.assertEqual(self.minted, [])

    def test_the_backup_key_takes_its_bucket_and_address_from_the_box_state_only(self):
        self.outputs = {"gateways": {"value": {"c0test": {"backup_bucket": "c0test-gw-backups", "public_ips": ["45.76.1.2"]}}}}
        self.job(m.backup_key, self.root / "tree", "c0test")
        self.assertEqual(self.runs, [["output", "tofu/customers@box-c0test"]])
        self.assertEqual(self.minted, [["mint", "c0test-gw-backups", "--perm", "Workers R2 Storage Bucket Item Write",
                                        "--bucket", "c0test-gw-backups", "--allow-ip", "45.76.1.2/32", "--fields", "s3",
                                        "--s3-names", "r2_access_key_id,r2_secret_access_key",
                                        "--env-file", str(self.root / "customers/c0test-backup.env")]])
        self.minted = []
        with self.assertRaisesRegex(m.Refused, "never writes over it"):
            self.job(m.backup_key, self.root / "tree", "c0test")
        (self.root / "customers/c0test-backup.env").unlink()
        self.outputs["gateways"]["value"]["c0test"]["public_ips"] = ["45.76.1.2", "2001:19f0:5:1::1"]
        self.job(m.backup_key, self.root / "tree", "c0test")
        self.assertEqual(self.minted[0][6:10], ["--allow-ip", "45.76.1.2/32", "--allow-ip", "2001:19f0:5:1::1/128"])
        (self.root / "customers/c0test-backup.env").unlink()
        row = {"backup_bucket": "c0test-gw-backups", "public_ips": ["45.76.1.2"]}
        for value in (None, {}, {"c9zzzz": row}, {"c0test": row, "c9zzzz": row}, {"c0test": {**row, "backup_bucket": "other"}},
                      {"c0test": {**row, "public_ips": []}}, {"c0test": {**row, "public_ips": ["10.0.0.4"]}},
                      {"c0test": {**row, "public_ips": ["0.0.0.0/0"]}}, {"c0test": {**row, "public_ips": ["45.76.1.2 --any-ip"]}},
                      {"c0test": {**row, "public_ips": [7]}}, {"c0test": {**row, "public_ips": ["45.76.1.2"] * 3}}):
            self.outputs, self.minted = {"gateways": {"value": value}}, []
            with self.subTest(value=value), self.assertRaises(m.Refused):
                self.job(m.backup_key, self.root / "tree", "c0test")
            self.assertEqual(self.minted, [])


if __name__ == "__main__":
    unittest.main()
