#!/usr/bin/env python3
"""Real Unix peers, /proc identities, shell/source children and parent death.

The default lifecycle fixture substitutes installation/custody, native
authentication, source/floor services, load_env and the provider executable.
The ordinary_pipeline fixture below instead retains real main_source/load_env,
source custody/mount/floor checks and synthetic credential parsing. The
actual helper, tofu dispatch/argument checks, source entry point, sockets,
SO_PEERCRED, pidfds, guardian, processes and state flocks are exercised. No
network, sudo, live credentials or providers. Root installation remains live
acceptance proof, not a claim made by this fixture.
"""
import runpy
import importlib.machinery
import importlib.util
import ast
import json
import os
import pty
import select
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

operator_hosts = runpy.run_path(str(Path(__file__).with_name("fixtures") / "operator-host.py"))
TEAM_BOX = operator_hosts["roboforge_box"]()
REHEARSAL_BOX = operator_hosts["rehearsal_box"]()

FILES = Path(__file__).resolve().parent.parent / "files"
SHA = "a" * 40


def put(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    path.chmod(0o700)


def function(text, name, replacement):
    start = text.index(name + "() {")
    end = text.index("\n}\n", start) + 2
    return text[:start] + replacement + text[end:]


def stub_native_admission(source):
    signatures = re.findall(r"^def native_admission\([^\n]*\):$", source, re.MULTILINE)
    if len(signatures) != 1:
        raise AssertionError("Expected exactly one native admission definition in fixture source")
    signature = signatures[0]
    stub = signature + "\n    return  # fixture native SSH/sudo boundary only"
    replaced = source.replace(signature, stub, 1)
    if replaced.count(stub) != 1:
        raise AssertionError("Native admission fixture substitution did not take effect")
    return replaced


def process_has_exited(pid):
    # Linux can reap the process before open() or during the read.
    try:
        proc_stat = Path(f"/proc/{pid}/stat").read_text()
    except (FileNotFoundError, ProcessLookupError):
        return True
    return proc_stat.rsplit(")", 1)[1].split()[0] == "Z"


class ProcessExitTests(unittest.TestCase):
    def test_proc_stat_disappears_before_or_during_read(self):
        for error in (FileNotFoundError, ProcessLookupError):
            with self.subTest(error=error), patch.object(Path, "read_text", side_effect=error):
                self.assertTrue(process_has_exited(123))

    def test_proc_stat_distinguishes_a_live_process_from_a_zombie(self):
        for state in ("S", "Z"):
            with self.subTest(state=state), patch.object(Path, "read_text", return_value=f"123 (child) {state} 1"):
                self.assertEqual(process_has_exited(123), state == "Z")

    def test_unexpected_read_failure_still_fails(self):
        with patch.object(Path, "read_text", side_effect=PermissionError), self.assertRaises(PermissionError):
            process_has_exited(123)


class JobContextTests(unittest.TestCase):
    def setUp(self):
        previous = os.umask(0o077)
        self.addCleanup(os.umask, previous)
        self.work = tempfile.TemporaryDirectory(prefix="pj-")
        self.addCleanup(self.work.cleanup)
        self.base = Path(self.work.name)
        self.shelf = self.base / "shelf"
        self.lib = self.shelf / "libexec/platform-runner"
        self.owner = self.shelf / "sbin/platform-reviewed-apply"
        self.tofu = self.shelf / "sbin/platform-tofu"
        self.tree = self.base / "tree"
        self.tree.mkdir()
        for stack in ("console", "customers", "grafana", "bootstrap", "retire", "gateway-widgets", "stripe", "keycloak", "keycloak-host", "crabbox-coordinator", "prod-forge-openbao", "github"):
            folder = self.tree / "tofu" / stack
            folder.mkdir(parents=True)
            (folder / "main.tf").write_text("# approved fixture\n")
        (self.tree / "customers").mkdir()
        put(self.tree / "scripts/customers/forms.py", "def check(text): return {}\n")
        self.store = self.base / "sources" / SHA
        self.store.parent.mkdir()
        shutil.copytree(self.tree, self.store)
        self.locks = self.base / "locks"
        self.locks.mkdir(mode=0o700)
        (self.base / "order").mkdir(mode=0o700)
        self.events = self.base / "events"
        self.helper = self.lib / "platform-job-context"
        text = (FILES / "platform-job-context").read_text()
        # Substitute installed path/custody at one fixture boundary, without
        # weakening any socket, proc, argv, PID, lifetime or authority logic.
        text = text.replace("UID = 0", f"UID = {os.getuid()}")
        text = text.replace('LOCAL_ROOTS = ("/usr/local/sbin", "/usr/local/libexec/platform-runner")',
                            f"LOCAL_ROOTS = ({str(self.shelf / 'sbin')!r}, {str(self.lib)!r})")
        text = text.replace('for item in (Path(path), *Path(path).parents):',
                            f'for item in (p for p in (Path(path), *Path(path).parents) if str(p).startswith({str(self.base)!r})):')
        text = text.replace('dir="/run"', f'dir={str(self.base)!r}')
        text = text.replace('HAVEN_ANSIBLE = "/opt/platform-tools/bin/ansible-playbook"', "HAVEN_ANSIBLE = " + repr(str(self.base / "bin/ansible-playbook")))
        if self._testMethodName == "test_box_workspace_and_parent_state_lock_fd_preserved":
            # Only in this fixture's temporary helper. Keep stderr discarded,
            # emit a fixed category after refusal and never include argv.
            catch = '        print("platform-job-context: installed live parent/child contract refused", file=sys.stderr)'
            report = """        if argv[:1] == ["guard"]:
            error = sys.exception()
            why = {"guardian lost parent": "parent",
                   "guardian target is not the owner's child group": "group",
                   "guardian requires installed owner and bounded child": "invocation",
                   "guardian pid identity changed": "ticks",
                   "job process is not live root": "identity"}.get(str(error), "other")
            if isinstance(error, OSError):
                why = "os-" + str(error.errno)
            print(why, flush=True)
"""
            check = 'if guard.stdout.readline(16) != b"ready\\n":'
            refuse = 'raise ValueError("child lifetime guardian refused")'
            for snippet in (catch, check, refuse):
                self.assertEqual(text.count(snippet), 1)
            text = text.replace(catch, report + catch)
            text = text.replace(check, 'if (notice := guard.stdout.readline(16)) != b"ready\\n":')
            text = text.replace(refuse, """reason = notice.strip().decode("ascii", "ignore")
                        if not re.fullmatch(r"parent|group|invocation|ticks|identity|other|os-[0-9]+", reason):
                            reason = "unknown" if notice else "eof"
                        raise ValueError("child lifetime guardian refused: " + reason +
                                         " child_live=" + str(ticks(child.pid) is not None) +
                                         " guard=" + str(guard.poll()))""")
        put(self.helper, text)
        approved = (FILES / "platform-approved-source").read_text()
        approved = approved.replace('SOURCES = "/opt/platform-tools/sources"', f'SOURCES = {str(self.base / "sources")!r}')
        approved = approved.replace('CURRENT = "/opt/platform-tools/current"', f'CURRENT = {str(self.shelf)!r}')
        put(self.shelf / "installed-tools.json", json.dumps({"source": SHA}))
        approved = approved.replace('info.st_uid != 0', f'info.st_uid != {os.getuid()}')
        approved = approved.replace('for part in [path, *list(_parents(path))]:',
                                    f'for part in (p for p in [path, *list(_parents(path))] if p.startswith({str(self.base)!r})):')
        put(self.lib / "platform-approved-source", approved)
        loader = importlib.machinery.SourceFileLoader("fixture_approved", str(self.lib / "platform-approved-source"))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        for path in sorted(self.store.rglob("*"), reverse=True):
            path.chmod(0o500 if path.is_dir() or path.stat().st_mode & 0o111 else 0o400)
        self.store.chmod(0o500)
        Path(str(self.store) + ".json").write_text(json.dumps({"source": SHA, "verified_install": True,
                                                              "tree": module.manifest(str(self.store), immutable=True)}))
        (self.tree / ".platform-approved-source").write_text(SHA + "\n")
        put(self.shelf / "sbin/platform-go-claim", f'''
def owner_wire(tool, args):
    return "reviewed fixture " + {SHA!r} if {SHA!r} in args else None
''')
        source = (FILES / "platform-role-self").read_text()
        provider = next(n for n in ast.parse(source).body
                        if isinstance(n, ast.FunctionDef) and n.name == "provider_customers")
        self.provider_customers = ast.get_source_segment(source, provider)
        put(self.shelf / "sbin/platform-role-self", f'''
import importlib.machinery, importlib.util, json
{self.provider_customers}
LIBEXEC = {str(self.lib)!r}
CONFIG = {str(self.base / "config.json")!r}
class Refused(Exception): pass
def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module
''')
        (self.base / "config.json").write_text(json.dumps({"repo": "arcforgelabs/platform"}))
        src = (FILES / "platform-tofu-source").read_text()
        src = src.replace("TOOLS = tools_root(__file__)", f"TOOLS = {str(self.shelf)!r}")
        src = src.replace("os.geteuid() != 0", f"os.geteuid() != {os.getuid()}")
        put(self.lib / "platform-tofu-source", src)
        # Run the real shell contract and real flock code; only privileged
        # installation/credential boundaries and provider effects are replaced.
        tofu = (FILES / "platform-tofu").read_text()
        tofu = tofu.replace("TOOLS=/usr/local", f"TOOLS={self.shelf}")
        tofu = tofu.replace("/var/lib/platform-order-runner/", f"{self.base}/order/")
        tofu = tofu.replace('export PATH=/opt/platform-tools/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin',
                            f'export PATH={self.base}/bin:/usr/bin:/bin')
        tofu = tofu.replace('[ "$(id -u)" = 0 ]', f'[ "$(id -u)" = {os.getuid()} ]')
        tofu = tofu.replace("LOCK_DIR=/run/platform-tofu", f"LOCK_DIR={self.locks}")
        tofu = tofu.replace("SOURCE_DIR=/var/lib/platform-tofu-source", f"SOURCE_DIR={self.base}/sources")
        tofu = tofu.replace("APPLIED_DIR=/var/lib/platform-tofu-applied", f"APPLIED_DIR={self.base}/applied")
        tofu = tofu.replace('/run/platform-tofu.XXXXXX', str(self.base / 'scratch.XXXXXX'))
        tofu = function(tofu, "trusted", 'trusted() {\n  [ -e "$1" ] || die "fixture installed path missing"\n}')
        tofu = function(tofu, "check_path", 'check_path() {\n  : # fixture installation boundary\n}')
        tofu = function(tofu, "root_tree", 'root_tree() {\n  : # fixture custody boundary (job helper checks exact cwd)\n}')
        tofu = function(tofu, "load_env", 'load_env() {\n  : # no provider/backend credentials in fixture\n}')
        tofu = tofu.replace('[ "$owner" != 0 ]', f'[ "$owner" != {os.getuid()} ]')
        put(self.tofu, tofu)
        put(self.base / "bin/systemctl", "#!/bin/sh\nexit 0\n")
        put(self.base / "bin/tofu", f'''#!/usr/bin/python3
import json, os, sys, time
from pathlib import Path
with open({str(self.events)!r}, "a") as stream:
    stream.write(json.dumps(dict(argv=sys.argv[1:], cwd=os.getcwd(), workspace=os.environ.get("TF_WORKSPACE"))) + "\\n")
if os.environ.get("WAIT_PROVIDER"):
    Path({str(self.base / "provider-pid")!r}).write_text(str(os.getpid()))
    while True: time.sleep(1)
if sys.argv[1:2] == ["plan"]:
    out = next(a[5:] for a in sys.argv if a.startswith("-out="))
    Path(out).write_text("saved-plan")
if sys.argv[1:2] == ["apply"] and not Path(sys.argv[-1]).exists(): sys.exit(9)
if sys.argv[1:2] == ["show"]: print('{{"resource_changes":[]}}')
if sys.argv[1:3] == ["workspace", "show"]: print("drill")
if sys.argv[1:2] == ["output"]:
    print(json.dumps({{
        "build_service_token": {{"value": {{"client_id":"fixture.access","client_secret":"fixture-secret"}}}},
        "order_runner_api_token": {{"value": {{"client_id": "fixture.access", "client_secret": "fixture-secret"}}}},
        "url": {{"value": "https://fixture.invalid"}}, "shared_token": {{"value": "fixture-token"}},
        "access_client_id": {{"value": "fixture.access"}}, "access_client_secret": {{"value": "fixture-secret"}},
        "console_accounts_client": {{"value": {{"client_id": "fixture", "client_secret": "fixture-secret"}}}},
        "application_staff_subjects": {{"value": {{}}}},
        "admin_api_service_token": {{"value": {{"client_id": "fixture", "client_secret": "fixture-secret"}}}},
        "tunnel_token": "fixture-token", "c0test": {{"account":"fixture","ssh_hostname":"fixture"}},
        "client_id": "fixture", "client_secret": "fixture"
    }}))
if False:
    print('{{"c0test":{{"account":"fixture","ssh_hostname":"fixture"}},"client_id":"fixture","client_secret":"fixture"}}')
''')
        self.prelude = f'''
import importlib.machinery, importlib.util, json, os, subprocess, sys, time
from pathlib import Path
loader = importlib.machinery.SourceFileLoader("job", {str(self.helper)!r})
job = importlib.util.module_from_spec(importlib.util.spec_from_loader("job", loader))
loader.exec_module(job)
TREE = {str(self.tree)!r}
TOFU = {str(self.tofu)!r}
SOURCE = {str(self.lib / "platform-tofu-source")!r}
SHA = {SHA!r}
'''

    def run_owner(self, body, *, args=None, timeout=20):
        put(self.owner, "#!/usr/bin/python3 -I\n" + self.prelude + body)
        args = args or ["tofu/console", SHA, "0", "0"]
        return subprocess.run([sys.executable, "-I", str(self.owner), *args], capture_output=True, text=True, timeout=timeout)

    def rows(self):
        return [json.loads(row) for row in self.events.read_text().splitlines()] if self.events.exists() else []

    def test_reef_provider_child_is_fixed_to_its_direct_owner_and_saved_plan(self):
        loader = importlib.machinery.SourceFileLoader("reef_job_context", str(self.helper))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        wire = ["reef-support-apply", SHA, "reef-exact-job", "b" * 64]
        job = module.Job.__new__(module.Job)
        job.owner, job.owner_args, job.sha = "/installed/platform-role-direct", wire, SHA
        job._policy(wire, {})
        for changed in (wire[:-1] + ["c" * 64], wire[:2] + ["other-job", wire[3]],
                        ["apply", "tofu/customers", SHA]):
            with self.assertRaisesRegex(ValueError, "Reef apply differs"):
                job._policy(changed, {})
        job.owner = "/installed/platform-reviewed-apply"
        with self.assertRaisesRegex(ValueError, "Reef apply differs"):
            job._policy(wire, {})

    def test_private_staff_preview_is_bound_to_one_box_and_plan(self):
        loader = importlib.machinery.SourceFileLoader("staff_job_context", str(self.helper))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        job = module.Job.__new__(module.Job)
        gid = "22222222-2222-4222-8222-222222222222"
        job.owner = "/installed/platform-order-runner"
        job.owner_args = ["staff-cloud", gid, "b11111"]
        job.authority = {"kind": "installed"}
        env = dict(PLATFORM_TOFU_JOB="order-runner", PLATFORM_TOFU_PROFILE="staff-db-preview")
        args = ["tofu", "tofu/customers@box-b11111"]
        plan = f"/var/lib/platform-order-runner/preview-{gid}-b11111.tfplan"
        job._policy(args + ["init", "-input=false", "-lockfile=readonly", "-no-color"], env)
        job._policy(args + ["plan", "-input=false", "-no-color", "-out=" + plan], env)
        job._policy(args + ["show", "-json", plan], env)
        for bad in (args + ["apply", plan], args + ["show", "-json", plan + ".other"],
                    ["tofu", "tofu/customers@box-b22222", "show", "-json", plan]):
            with self.assertRaises(ValueError):
                job._policy(bad, env)
        job.owner_args[0] = "grant"
        with self.assertRaises(ValueError):
            job._policy(args + ["show", "-json", plan], env)

    def test_fixed_listing_preservation_custody_and_selected_binary(self):
        loader = importlib.machinery.SourceFileLoader("listing_job_context", str(self.helper))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        job = module.Job.__new__(module.Job)
        mode = f"console-list-{REHEARSAL_BOX}"
        job.owner, job.owner_args, job.sha = str(self.owner), [mode, SHA], SHA
        job.authority, job.source, job._approved = {"kind": "installed"}, str(self.tree), None
        job._artifacts, job._plans = set(), {}
        job._baseline = job._manifest(job.source)
        prefix = ["tofu", "tofu/console"]
        full = prefix + ["plan", "-input=false", "-no-color", "-out=reviewed.tfplan"]
        selected = full + ["-var-file=console-listing.tfvars.json", "-target=cloudflare_workers_kv.claws"]
        apply = prefix + ["apply", "-input=false", "-no-color", "reviewed.tfplan"]
        show = prefix + ["show", "-json", "reviewed.tfplan"]
        env = {"PLATFORM_TOFU_JOB": "reviewed-apply", "PLATFORM_TOFU_PROFILE": mode}
        with self.assertRaises(ValueError):
            job._policy(selected, env)
        with self.assertRaises(ValueError):
            job.accept_console_listing_input()

        def save_and_show(args, data):
            job._policy(args, env)
            job._allow_plan(args)
            pending = job._plan_start(args)
            Path(pending["path"]).write_text(data)
            job._plan_done(pending, 0)
            job._plan_done(job._plan_start(show), 0)

        save_and_show(full, "full-plan fixture")
        with self.assertRaisesRegex(ValueError, "may not apply the full"):
            job._plan_start(apply)
        artifact = self.tree / "tofu/console/console-listing.tfvars.json"
        artifact.write_text('{"console_listing_preserve":[{"name":"c0test"}]}')
        job.accept_console_listing_input()
        with self.assertRaises(ValueError):
            job._policy(selected[:-1] + ["-target=cloudflare_workers_kv.other"], env)
        job.owner_args = ["tofu/console", SHA, "0", "1"]
        with self.assertRaisesRegex(ValueError, "cannot borrow"):
            job._policy(selected, env)
        job.owner_args = [mode, SHA]
        artifact.write_text("{}")
        with self.assertRaisesRegex(ValueError, "protected approved source changed"):
            job._verify_source()
        artifact.write_text('{"console_listing_preserve":[{"name":"c0test"}]}')
        job._verify_source()
        save_and_show(selected, "selected-plan fixture")
        job._plan_start(apply)
        with self.assertRaisesRegex(ValueError, "unknown/used plans cannot replay"):
            job._plan_start(apply)

    def test_fixed_keycloak_rotation_admits_only_its_targeted_plan(self):
        loader = importlib.machinery.SourceFileLoader("rotation_job_context", str(self.helper))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        job = module.Job.__new__(module.Job)
        job.owner, job.owner_args, job.sha = str(self.owner), ["keycloak-tunnel-rotate", SHA], SHA
        job.authority = {"kind": "installed"}
        base = ["tofu", "tofu/keycloak-host", "plan", "-input=false", "-no-color", "-out=reviewed.tfplan"]
        env = {"PLATFORM_TOFU_JOB": "reviewed-apply"}
        job._policy(base + ["-target=cloudflare_zero_trust_tunnel_cloudflared.keycloak"], env)
        for alternate in ([], ["-target=cloudflare_dns_record.accounts"], ["-destroy"]):
            with self.assertRaisesRegex(ValueError, "fixed tunnel plan"):
                job._policy(base + alternate, env)

    def test_real_sibling_wrappers_use_registered_provider_children(self):
        # Load each actual wrapper's provider function, not a mocked Job.run.
        # Removing its provider_run integration makes the real tofu shell fail
        # admission because copying an environment selector does not enroll it.
        cases = (("platform-retire-worker", "hooks", "retire", "import.tfplan"),
                 ("platform-gateway-widgets", "apply", "gateway-widgets", "widgets.tfplan"),
                 ("platform-order-setup", "state-buckets", "bootstrap", "order-setup.tfplan"),
                 ("platform-order-setup", "sure-state-bucket", "bootstrap", "order-setup.tfplan"),
                 ("platform-order-setup", "clawrouter-staging-state-bucket", "bootstrap", "order-setup.tfplan"),
                 ("platform-order-setup", "runner-canary-state-bucket", "bootstrap", "order-setup.tfplan"))
        for name, mode, stack, plan in cases:
            with self.subTest(owner=name):
                self.events.unlink(missing_ok=True)
                self.owner = (self.lib if name == "platform-retire-worker" else self.shelf / "sbin") / name
                wrapper = self.base / (name + "-actual.py")
                shutil.copyfile(FILES / name, wrapper)
                selections = {"state-buckets": '-exclude=cloudflare_r2_bucket.state["gateway-widgets"]',
                              "sure-state-bucket": '-target=cloudflare_r2_bucket.state["sure-host"]',
                              "clawrouter-staging-state-bucket": '-target=cloudflare_r2_bucket.state["clawrouter-staging"]',
                              "runner-canary-state-bucket": '-target=cloudflare_r2_bucket.state["runner-canary"]'}
                flags = [selections[mode]] if mode in selections else []
                commands = [["init", "-input=false", "-lockfile=readonly"],
                            ["plan", "-input=false", *flags, "-out=" + plan],
                            ["show", "-json", plan], ["apply", "-input=false", plan]]
                if name != "platform-retire-worker":
                    commands[0].append("-no-color")
                    commands[1].insert(2, "-no-color")
                    commands[3].insert(2, "-no-color")
                body = f'''
import types
loader = importlib.machinery.SourceFileLoader("actual_wrapper", {str(wrapper)!r})
actual = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(actual)
actual.RS = types.SimpleNamespace(PATH="/usr/bin:/bin")
actual.TOFU = TOFU
actual.PLATFORM_TOFU = TOFU
with job.start(__file__, SHA, TREE, authority="installed") as context:
    actual._JOB = context
    for args in {commands!r}:
        if {name!r} == "platform-gateway-widgets":
            actual.tofu(TREE, "tofu/{stack}", *args)
        elif {mode!r} in ("sure-state-bucket", "runner-canary-state-bucket", "clawrouter-staging-state-bucket"):
            actual.tofu(TREE, *args, profile={mode!r})
        else:
            actual.tofu(TREE, *args)
'''
                run = self.run_owner(body, args=[mode, SHA])
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual([r["argv"][0] for r in self.rows()], ["init", "plan", "show", "apply"])
                # Each flow must use its own source/plan contract, not leave a
                # previous sibling's artifacts in the next installed copy.
                (self.tree / "tofu" / stack / plan).unlink()

    def test_sure_bucket_scope_cannot_be_borrowed_by_the_other_setup_mode(self):
        loader = importlib.machinery.SourceFileLoader("bucket_job_context", str(self.helper))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        job = module.Job.__new__(module.Job)
        job.owner, job.sha = str(self.shelf / "sbin/platform-order-setup"), SHA
        job.authority = {"kind": "installed"}
        target = '-target=cloudflare_r2_bucket.state["sure-host"]'
        canary = '-target=cloudflare_r2_bucket.state["runner-canary"]'
        exclude = '-exclude=cloudflare_r2_bucket.state["gateway-widgets"]'
        env = {"PLATFORM_TOFU_JOB": "order-setup"}
        for mode, profile, selection in (
            ("sure-state-bucket", "", target), ("sure-state-bucket", "sure-state-bucket", exclude),
            ("state-buckets", "sure-state-bucket", target), ("state-buckets", "", target),
            ("state-buckets", "runner-canary-state-bucket", canary),
            ("sure-state-bucket", "sure-state-bucket", canary),
            ("runner-canary-state-bucket", "runner-canary-state-bucket", target),
        ):
            job.owner_args = [mode, SHA]
            args = ["tofu", "tofu/bootstrap", "plan", "-input=false", "-no-color", selection, "-out=order-setup.tfplan"]
            with self.subTest(mode=mode, profile=profile, selection=selection):
                with self.assertRaisesRegex(ValueError, "fixed bucket plan"):
                    job._policy(args, {**env, "PLATFORM_TOFU_PROFILE": profile})

    def test_widgets_plan_requires_read_profile_and_rejects_apply_before_provider(self):
        self.owner = self.shelf / "sbin/platform-gateway-widgets"
        run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    command = [TOFU, "tofu", "tofu/gateway-widgets", "init", "-input=false", "-lockfile=readonly", "-no-color"]
    env = {"PLATFORM_TOFU_JOB": "gateway-widgets"}
    try: context.run(command, cwd=TREE, env=env, capture_output=True)
    except ValueError: pass
    else: raise AssertionError("plan started without read-only profile")
    env["PLATFORM_WIDGETS_PLAN"] = "1"
    result = context.run(command, cwd=TREE, env=env, capture_output=True)
    assert result.returncode == 0, result.stderr
    try: context.run([TOFU, "tofu", "tofu/gateway-widgets", "apply", "-input=false", "-no-color", "widgets.tfplan"], cwd=TREE, env=env, capture_output=True)
    except ValueError: pass
    else: raise AssertionError("plan admitted apply")
''', args=["plan", SHA])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual([row["argv"][0] for row in self.rows()], ["init"])

    def test_provider_id_uses_only_installed_adapter_before_any_candidate(self):
        self.owner = self.shelf / "sbin/platform-customer-gateway"
        # Source tree scripts must never receive the synthetic provider key.
        put(self.tree / "scripts/vultr/roboforge-binding.py", "raise SystemExit('candidate must not run')\n")
        # Refresh the fixture snapshot to include the hostile candidate as data.
        self.store.chmod(0o700)
        (self.store / "scripts").chmod(0o700)
        shutil.copytree(self.tree / "scripts/vultr", self.store / "scripts/vultr")
        for path in sorted(self.store.rglob("*"), reverse=True):
            path.chmod(0o500 if path.is_dir() or path.stat().st_mode & 0o111 else 0o400)
        self.store.chmod(0o500)
        loader = importlib.machinery.SourceFileLoader("adapter_snapshot", str(self.lib / "platform-approved-source"))
        approved = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(approved)
        Path(str(self.store) + ".json").write_text(json.dumps({"source": SHA, "verified_install": True,
            "tree": approved.manifest(str(self.store), immutable=True)}))
        secrets = self.base / "secrets/plan"
        secrets.mkdir(parents=True)
        (secrets / "customers.env").write_text("TF_VAR_vultr_api_key=fixture-provider-key\nUNRELATED=must-not-reach-adapter\n")
        shell = self.tofu.read_text().replace("SECRETS=/etc/arcforge/secrets/platform", "SECRETS=" + str(secrets.parent))
        put(self.tofu, shell)
        server = "12345678-1234-1234-1234-123456789abc"
        put(self.lib / "platform-roboforge-provider-reader", f"import sys\nassert sys.stdin.read() == 'fixture-provider-key\\n'\nprint({server!r})\n")
        body = '''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    result = context.run([TOFU, "roboforge-provider-id"], cwd=TREE, env={}, capture_output=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.decode().strip() == "12345678-1234-1234-1234-123456789abc"
'''
        run = self.run_owner(body, args=["roboforge-provider-compare", TEAM_BOX, SHA])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.rows(), [])
        # Missing installed reader refuses, rather than falling back to the tree.
        (self.lib / "platform-roboforge-provider-reader").unlink()
        run = self.run_owner(body, args=["roboforge-provider-compare", TEAM_BOX, SHA])
        self.assertNotEqual(run.returncode, 0)
        self.assertNotIn("fixture-provider-key", run.stderr)

    def test_sibling_mains_start_the_real_context(self):
        # Replace only fetch/hardware and final effect work. The actual main,
        # shared provider_job, wrapper tofu function, helper and shell run.
        role_source = (FILES / "platform-role-self").read_text()
        provider = next(n for n in ast.parse(role_source).body
                        if isinstance(n, ast.FunctionDef) and n.name == "provider_job")
        provider_source = ast.get_source_segment(role_source, provider)
        config = self.base / "runner.json"
        config.write_text(json.dumps({"repo": "arcforgelabs/platform"}))
        put(self.lib / "platform-github-token", "#!/usr/bin/python3\nimport sys\ndef installation_token(p): return 'fixture'\ndef github(*a): return {}\nif __name__ == '__main__': print('ghs_' + 'A' * 40)\n")
        put(self.lib / "platform-plan-source", "import contextlib\n@contextlib.contextmanager\ndef tarball(*a): yield None\n")
        role = self.shelf / "sbin/platform-role-self"
        put(role, self.prelude + f'''
import shutil
TOOLS = {str(self.shelf)!r}
LIBEXEC = {str(self.lib)!r}
PATH = "/usr/bin:/bin"
LOCK_DIR = {str(self.base)!r}
ROLE_LOCK = "gateway-role"
CONFIG = {str(config)!r}
class Refused(Exception): pass
def host_lock(*a, **kw): return os.open({str(self.base / 'owner-lock')!r}, os.O_CREAT | os.O_RDWR, 0o600)
def require_owner_go(*a): pass # hardware boundary only
def resolve(github, repo, token, sha, **kw): return sha
def unpack(stream, dest, tops): shutil.copytree(TREE, dest, dirs_exist_ok=True)
{self.provider_customers}
def installed_source(): return load("fixture_source", LIBEXEC + "/platform-approved-source")
def operation_requires_go(tool, args):
    return load("real_operation_classifier", LIBEXEC + "/canonical-claims").operation_requires_go(tool, args)
def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module
''' + provider_source + "\n")
        put(self.lib / "platform-operator-command", (FILES / "platform-operator-command").read_text())
        canonical = (FILES / "platform-go-claim").read_text().replace('FORCED_COMMAND = "/usr/local/libexec/platform-runner/platform-operator-command"', 'FORCED_COMMAND = ' + repr(str(self.lib / "platform-operator-command")))
        put(self.lib / "canonical-claims", canonical)
        for name, mode, stack, plan in (("platform-retire-worker", "hooks", "retire", "import.tfplan"),
                                       ("platform-gateway-widgets", "apply", "gateway-widgets", "widgets.tfplan"),
                                       ("platform-order-setup", "state-buckets", "bootstrap", "order-setup.tfplan")):
            with self.subTest(owner=name):
                self.events.unlink(missing_ok=True)
                self.owner = (self.lib if name == "platform-retire-worker" else self.shelf / "sbin") / name
                source = (FILES / name).read_text()
                source = source[:source.rindex('if __name__ == "__main__":')]
                source = source.replace("if os.geteuid() != 0:", f"if os.geteuid() != {os.getuid()}:")
                source = source.replace('SOURCE_WORK = "/var/lib/platform-order-setup"', f'SOURCE_WORK = {str(self.base / "setup-work")!r}')
                source = source.replace('JOB = SECRETS / "gateway-widgets-job"', f'JOB = Path({str(self.base / "widgets-job")!r})')
                source = source.replace('info.st_uid != 0', f'info.st_uid != {os.getuid()}')
                # A real provider call from actual main must fail if main does
                # not bind _JOB, even though all installed paths are present.
                dispatch = (f'tofu(dest, "tofu/{stack}", "init", "-input=false", "-lockfile=readonly", "-no-color")'
                            if name == "platform-gateway-widgets" else
                            'tofu(dest, "init", "-input=false", "-lockfile=readonly", "-no-color")'
                            if name == "platform-order-setup" else
                            'tofu(dest, "init", "-input=false", "-lockfile=readonly")')
                ending = f'''
ROLE_SELF = {str(role)!r}
TOFU = {str(self.tofu)!r}
PLATFORM_TOFU = TOFU
TOOLS = {str(self.shelf)!r}
def run(*args):
    dest = args[-1]
    {dispatch}
    return 0
sys.exit(main(sys.argv[1:]))
'''
                put(self.owner, source + ending)
                run = subprocess.run([sys.executable, "-I", str(self.owner), mode, SHA],
                                     capture_output=True, text=True, timeout=20)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual([r["argv"][0] for r in self.rows()], ["init"])

    def owner_role_fixture(self):
        """Installed owner fixture: ONLY fetch/hardware/installation boundaries."""
        role_source = (FILES / "platform-role-self").read_text()
        provider = next(n for n in ast.parse(role_source).body if isinstance(n, ast.FunctionDef) and n.name == "provider_job")
        put(self.lib / "platform-operator-command", (FILES / "platform-operator-command").read_text())
        canonical = (FILES / "platform-go-claim").read_text()
        canonical = canonical.replace('FORCED_COMMAND = "/usr/local/libexec/platform-runner/platform-operator-command"',
                                      "FORCED_COMMAND = " + repr(str(self.lib / "platform-operator-command")))
        put(self.lib / "canonical-claims", canonical)
        config = self.base / "runner.json"
        config.write_text(json.dumps({"repo": "arcforgelabs/platform"}))
        put(self.lib / "platform-github-token", "#!/usr/bin/python3\nimport sys\ndef installation_token(p): return 'fixture'\ndef github(*a): return {}\nif __name__ == '__main__': print('ghs_' + 'A' * 40)\n")
        put(self.lib / "platform-plan-source", "import contextlib\n@contextlib.contextmanager\ndef tarball(*a): yield None\n")
        role = self.shelf / "sbin/platform-role-self"
        put(role, self.prelude + f'''
import shutil
TOOLS = {str(self.shelf)!r}
LIBEXEC = {str(self.lib)!r}
PATH = {str(self.base / "bin") + ":/usr/bin:/bin"!r}
ROLE_LOCK = "gateway-role"
CONFIG = {str(config)!r}
class Refused(Exception): pass
LOCK_DIR = {str(self.locks)!r}
def host_lock(name, shared=False, **kw):
    import fcntl
    fd = os.open(os.path.join(LOCK_DIR, name + ".lock"), os.O_CREAT | os.O_RDWR, 0o600)
    fcntl.flock(fd, fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
    return fd
def not_older(*a, **kw): pass # external ancestry/floor boundary
def record(sha, path):
    Path(path).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    Path(path).write_text(sha)
def require_owner_go(tool, args):
    with open({str(self.base / "source-touches")!r}, "a") as stream: stream.write(json.dumps([tool, args]) + "\\n")
    # physical hardware boundary only; never child admission
def resolve(github, repo, token, sha, **kw): return sha
def unpack(stream, dest, tops): shutil.copytree(TREE, dest, dirs_exist_ok=True)
{self.provider_customers}
def installed_source(): return load("fixture_source", LIBEXEC + "/platform-approved-source")
def operation_requires_go(tool, args):
    return load("canonical_runtime", LIBEXEC + "/canonical-claims").operation_requires_go(tool, args)
def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module
''' + ast.get_source_segment(role_source, provider) + "\n")
        return role

    def actual_owner_main(self, name, args, extra="", input=None):
        role = self.owner_role_fixture()
        self.owner = self.shelf / "sbin" / name
        source = (FILES / name).read_text()
        source = source[:source.rindex('if __name__ == "__main__":')]
        source = source.replace('if os.geteuid() != 0:', f'if os.geteuid() != {os.getuid()}:')
        source = source.replace('TOOLS = tools_root(__file__)', f'TOOLS = {str(self.shelf)!r}')
        source = source.replace('st.st_uid != 0', f'st.st_uid != {os.getuid()}')
        source = source.replace('info.st_uid != 0', f'info.st_uid != {os.getuid()}')
        source = source.replace('dir="/run"', f'dir={str(self.base)!r}')
        source = source.replace('"/usr/bin/systemctl"', repr(str(self.base / "bin/systemctl")))
        put(self.owner, source + f'''
WORK = {str(self.base / (name + "-work"))!r}
SOURCE_WORK = {str(self.base / "source-jobs")!r}
ROLE_SELF = {str(role)!r}
APPLIED_DIR = {str(self.base / "applied")!r}
''' + extra + '\nsys.exit(main(sys.argv[1:]))\n')
        if getattr(self, "composed_claims", False):
            return self.composed_dispatch(role, name, args, input)
        return subprocess.run([sys.executable, "-I", str(self.owner), *args], capture_output=True, text=True, input=input, timeout=30)

    def composed_dispatch(self, role, name, args, input):
        """Real dispatcher, owner, claim and mint window; only uid/path/sudo
        installation and physical opening approval are offline boundaries.

        No request/reply, claim, runtime owner gate, /proc argv/parent lookup,
        SO_PEERCRED, single-use set or run_rows implementation is mocked.
        """
        import select
        selector = self.lib / "platform-operator-command"
        put(selector, (FILES / "platform-operator-command").read_text())
        window_dir = self.base / "claim-window"; window_dir.mkdir(exist_ok=True, mode=0o700)
        audit = self.base / "claim-audit.jsonl"
        claim_path = self.shelf / "sbin/platform-go-claim"
        claim = (FILES / "platform-go-claim").read_text()
        claim = claim.replace('FORCED_COMMAND = "/usr/local/libexec/platform-runner/platform-operator-command"',
                              "FORCED_COMMAND = " + repr(str(selector)))
        claim = claim.replace('WINDOW_DIR = "/run/platform-key-window"', "WINDOW_DIR = " + repr(str(window_dir)))
        claim = claim.replace('if os.geteuid() != 0:', 'if os.geteuid() != ' + str(os.getuid()) + ':')
        requests = self.base / "claim-requests.jsonl"
        # Observation only: preserve the real socket request and response.
        claim = claim.replace('        folder = os.lstat(os.path.dirname(path))',
            '        with open(' + repr(str(requests)) + ', "a") as stream: stream.write(json.dumps(dict(argv=sys.argv, body=body)) + chr(10))' + chr(10)
            + '        folder = os.lstat(os.path.dirname(path))')
        put(claim_path, claim)
        # Real installed role helper's claim call, with the existing fixture
        # retaining only its fetch/install/root boundaries.
        source = (FILES / "platform-role-self").read_text()
        functions = [n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == "require_owner_go"]
        with role.open("a") as stream: stream.write("\n" + ast.get_source_segment(source, functions[0]) + "\n")
        loader = importlib.machinery.SourceFileLoader("composed_selector", str(selector))
        forced = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader)); loader.exec_module(forced)
        loader = importlib.machinery.SourceFileLoader("composed_claim", str(claim_path))
        claims = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader)); loader.exec_module(claims)
        wire = claims.owner_wire(name, args)
        self.assertIsNotNone(wire)
        rows = forced.route(wire)
        gated = forced.operation_requires_go(rows) if hasattr(forced, "operation_requires_go") else (
            rows[0][0] not in forced.NO_GO and forced.lane_key(rows) not in forced.UNGATED)
        if gated:
            self.assertTrue(forced.owner_go(rows))
            self.assertIsNone(forced.gate(wire, rows))
        else:
            # Delegating an owner does not make its no-stop lane gated.
            self.assertFalse(forced.needs_go(rows))
            self.assertIsNone(forced.gate(wire, rows))
        sudo = self.base / "fixture-sudo"
        put(sudo, '#!/usr/bin/python3\nimport os,sys\nargs=sys.argv[1:]\nassert args.pop(0)=="-n"\n'
            + 'args[0]=args[0].replace("/usr/local",'+repr(str(self.shelf))+',1)\n'
            + 'os.environ["SUDO_USER"]="arc-operator"\n'
            + 'os.execv("/usr/bin/python3",["/usr/bin/python3","-I",*args])\n')
        dispatch = self.base / "dispatch.py"
        dispatch_source = selector.read_text().replace('"/usr/bin/sudo"', repr(str(sudo)))
        dispatch_source = dispatch_source[:dispatch_source.rindex('if __name__ == "__main__":')]
        put(dispatch, dispatch_source + f'\nrows=route({wire!r})\nassert admitted(rows,"arc-operator")\nsys.exit(run_rows(rows,claim=gate({wire!r},rows)))\n')
        command = ["/usr/bin/python3", "-I", str(dispatch)]
        def invoke():
            return subprocess.run(command, capture_output=True, text=True, input=input, timeout=30)
        if not gated:
            self.assertFalse((window_dir / "socket").exists())
            before = audit.read_text() if audit.exists() else ""
            result = invoke()
            self.assertEqual(audit.read_text() if audit.exists() else "", before)
            return result
        # The real mint-token window and caller walk use fixture-only host
        # prefix/UID translation, NOT synthetic argv/parent or an allow-all.
        mint = FILES.parents[3] / "scripts/cloudflare/mint-token"
        mt_source = mint.read_text()
        mt_source = mt_source.replace('WINDOW_PEER_UID = 0', 'WINDOW_PEER_UID = ' + str(os.getuid()))
        mt_source = mt_source.replace('["0", "0", "0", "0"]', repr([str(os.getuid())] * 4))
        mt_source = mt_source.replace('info.st_uid == 0', 'info.st_uid == ' + str(os.getuid()))
        mt_source = mt_source.replace('real.startswith(WINDOW_TOOL_ROOTS)', 'real.startswith(' + repr(str(self.shelf) + '/') + ')')
        mt_source = mt_source.replace('r"(?:/usr/local|/opt/platform-tools/releases/[0-9a-f]{40})/sbin/"',
                                       repr(re.escape(str(self.shelf)) + '/sbin/'))
        window_tool = self.base / "mint-token-fixture.py"
        mt_source = mt_source[:mt_source.rindex('if __name__ == "__main__":')]
        put(window_tool, mt_source + f'''
import time
original_caller = window_go_caller
def audited_caller(pid, wanted):
    result = original_caller(pid, wanted)
    with open({str(audit)!r}, "a") as stream:
        stream.write(json.dumps(dict(pid=pid, argv=cmdline(pid), parent_argv=cmdline(parent_of(pid)), wanted=wanted, admitted=result)) + "\\n")
    return result
window_held([], datetime.now(timezone.utc), 1, {str(window_dir / 'socket')!r},
            window_caller, None, time.monotonic, gos=json.loads(sys.argv[1]),
            go_caller=audited_caller, approve=lambda:None)
''')
        def start_window(wires):
            child = subprocess.Popen(["/usr/bin/python3", "-I", str(window_tool), json.dumps(wires)],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.addCleanup(lambda: stop_window(child))
            ready, _, _ = select.select([child.stdout], [], [], 5)
            self.assertTrue(ready, "window failed to report ready")
            line = child.stdout.readline()
            self.assertIn('"window_ready"', line, line + (child.stderr.read() if child.poll() is not None else ""))
            return child
        def stop_window(child):
            if child.poll() is None: child.terminate()
            out, err = child.communicate(timeout=5)
            if child.stdout: child.stdout.close()
            if child.stderr: child.stderr.close()
            # SIGTERM fixture stop need not run mint's full cmd_window signal
            # setup; remove only this reaped test window's stale Unix socket.
            (window_dir / "socket").unlink(missing_ok=True)
            return out, err
        # Both modes must stop BEFORE provider work with no window or only
        # another wire. Real refusal code arrives via owner main, not a stub.
        before = list(self.rows())
        missing = invoke(); self.assertNotEqual(missing.returncode, 0)
        self.assertEqual(self.rows(), before)
        wrong = start_window(["role-run " + SHA])
        try:
            denied = invoke(); self.assertNotEqual(denied.returncode, 0)
            self.assertEqual(self.rows(), before)
        finally: stop_window(wrong)
        if args[0] in ("warp-profile", "leak-guard-environment-apply"):
            # Reproduce the reviewed composition defect with the exact former
            # selector decision: it consumed this digest before owner main tried
            # the identical digest. No provider can run after that second refusal.
            old_decision = '        if args[0] in ("warp-profile", "leak-guard-environment-apply"):\n            return True\n'
            self.assertIn(old_decision, dispatch.read_text())
            fixed_dispatch = dispatch.read_text()
            dispatch.write_text(fixed_dispatch.replace(old_decision, "").replace(
                'args[0] not in ("warp-session", "seat-expiry")',
                'args[0] not in ("warp-profile", "warp-session", "seat-expiry")'))
            old_window = start_window([wire, "role-run " + SHA])
            old_requests = len(requests.read_text().splitlines())
            try:
                defect = invoke()
                self.assertNotEqual(defect.returncode, 0)
                self.assertEqual(self.rows(), before)
            finally:
                old_out, old_err = stop_window(old_window)
                dispatch.write_text(fixed_dispatch)
            self.assertEqual(old_out.count('"window_granted"'), 1, old_out + old_err)
            self.assertIn('"window_refused"', old_out)
            duplicate = [json.loads(line) for line in requests.read_text().splitlines()[old_requests:]]
            self.assertEqual([row["body"] for row in duplicate], [{"go": forced.go_hash(wire)}] * 2)
            self.assertEqual(duplicate[0]["argv"][-1:], [forced.go_hash(wire)])
            self.assertEqual(duplicate[1]["argv"][-2:], ["--owner", forced.go_hash(wire)])
        # Keep another unused wire so replay hits a LIVE real window's used
        # digest handling, rather than merely finding a closed socket.
        window = start_window([wire, "role-run " + SHA])
        try:
            start = len(audit.read_text().splitlines()) if audit.exists() else 0
            first_request = len(requests.read_text().splitlines())
            result = invoke()
            actual = [json.loads(line) for line in requests.read_text().splitlines()[first_request:]]
            self.assertEqual([row["body"] for row in actual], [{"go": forced.go_hash(wire)}])
            attempts = [json.loads(line) for line in audit.read_text().splitlines()[start:]]
            self.assertEqual(len(attempts), 1, attempts)
            self.assertTrue(attempts[0]["admitted"], attempts)
            self.assertEqual(attempts[0]["argv"][-2:], ["--owner", forced.go_hash(wire)])
            self.assertEqual(attempts[0]["parent_argv"], ["/usr/bin/python3", "-I", str(self.owner), *args])
            after = list(self.rows())
            replay = invoke(); self.assertNotEqual(replay.returncode, 0)
            self.assertEqual(self.rows(), after)
        finally:
            out, err = stop_window(window)
        self.assertEqual(out.count('"window_granted"'), 1, out + err)
        self.assertIn('"window_refused"', out)
        return result

    def test_unowned_direct_output_refuses_before_provider(self):
        for args in (["output", "tofu/console"],):
            with self.subTest(args=args):
                result = subprocess.run([str(self.tofu), *args], cwd=self.tree, input="yes\n", text=True, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.rows(), [])
                self.assertIn("parent", result.stderr)

    def test_native_infrastructure_secret_gate_reaches_actual_atomic_local_writer(self):
        script = FILES.parents[3] / "scripts/gateway/place-key"
        loader = importlib.machinery.SourceFileLoader("native_local_placement", str(script))
        placement = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(placement)
        target = self.base / "native-secrets/apply/vultr-identities.env"
        put(target, "AWS_ACCESS_KEY_ID=fixture\n")
        target.chmod(0o600)
        from unittest import mock
        denied = mock.Mock(side_effect=ValueError("native hardware denied"))
        with mock.patch.object(placement, "OWNER", os.getuid()), mock.patch.object(placement, "mint_module", return_value=type("Mint", (), {"master_from_openbao": denied})), self.assertRaises(ValueError):
            placement.main(["apply/vultr-identities.env", "VULTR_API_KEY"], stdin="V" * 36, secrets=str(target.parents[1]))
        self.assertEqual(target.read_text(), "AWS_ACCESS_KEY_ID=fixture\n")
        allowed = mock.Mock(return_value=b"approval sentinel")
        with mock.patch.object(placement, "OWNER", os.getuid()), mock.patch.object(placement, "mint_module", return_value=type("Mint", (), {"master_from_openbao": allowed})):
            placement.main(["apply/vultr-identities.env", "VULTR_API_KEY"], stdin="V" * 36, secrets=str(target.parents[1]))
        allowed.assert_called_once_with(path="kv-admin/data/platform/stack-write")
        self.assertIn("VULTR_API_KEY=" + "V" * 36, target.read_text())
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        for target_name in ("github-app.pem", "github-app.json", "boat-console/api-key", "clawrouter/admin-token"):
            self.assertTrue(placement.infrastructure_slot(target_name))
        for target_name in ("clawrouter/openai-boxes-key", "order-runner/stripe-restricted-key", "clawrouter/metronome-key"):
            self.assertFalse(placement.infrastructure_slot(target_name))

    def test_ordinary_owner_rechecks_native_policy_at_child_boundary(self):
        self.owner = self.shelf / "sbin/platform-ordinary-provider"
        run = self.run_owner('''
from pathlib import Path
admitted = Path(TREE).parent / "fixture-native-session"
def native_admission(argv):
    if not admitted.exists(): raise ValueError("fixture native policy revoked")
if __name__ == "__main__":
    admitted.write_text("eligible")
    with job.start(__file__, SHA, TREE, authority="installed") as context:
        admitted.unlink()
        try:
            context.run([TOFU,"apply","tofu/console",SHA],cwd=TREE,env={"PATH":"/usr/bin:/bin"},input=b"yes\\n",capture_output=True)
        except ValueError as reason:
            if "native policy revoked" not in str(reason):raise
        else:raise RuntimeError("revoked native owner registered a provider child")
''', args=["apply","tofu/console",SHA])
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertEqual(self.rows(),[])

    def test_ordinary_apply_reads_confirmation_from_real_terminal(self):
        # Real terminal + actual owner/shell/context. Native SSH/custody and
        # provider boundaries are the existing isolated pipeline fixture only.
        self.ordinary_pipeline_fixture()
        for answer in (b"yes\n", b"no\n", b"\x03"):
            with self.subTest(answer=answer):
                self.clear_pipeline_events()
                self.checkout_before = self.caller_checkout_contents()
                pid, terminal = pty.fork()
                if pid == 0:
                    env = dict(PATH="/usr/bin:/bin", LANG="C.UTF-8", **self.hostile)
                    result = subprocess.run([str(self.tofu), "apply", "tofu/console", SHA],
                                            cwd=self.tree, env=env)
                    if os.tcgetpgrp(0) != os.getpgrp(): os._exit(99)
                    print("TERMINAL-RESTORED", flush=True)
                    os._exit(result.returncode % 256)
                output, status = b"", None
                try:
                    deadline = time.monotonic() + 10
                    while b"Type yes:" not in output and time.monotonic() < deadline:
                        if select.select([terminal], [], [], 0.1)[0]:
                            try: output += os.read(terminal, 65536)
                            except OSError: break
                    self.assertIn(b"Type yes:", output, output.decode(errors="replace"))
                    os.write(terminal, answer)
                    while time.monotonic() < deadline:
                        done, current = os.waitpid(pid, os.WNOHANG)
                        if done:
                            status = current
                            break
                        if select.select([terminal], [], [], 0.1)[0]:
                            try: output += os.read(terminal, 65536)
                            except OSError: pass
                    self.assertIsNotNone(status, "terminal confirmation hung: " + output.decode(errors="replace"))
                    # Drain bytes written just before the supervisor exited.
                    while select.select([terminal], [], [], 0)[0]:
                        try: output += os.read(terminal, 65536)
                        except OSError: break
                    self.assertIn(b"TERMINAL-RESTORED", output)
                    code = os.waitstatus_to_exitcode(status)
                    if answer == b"yes\n":
                        self.assert_pipeline_admitted(subprocess.CompletedProcess([], code, "", output.decode(errors="replace")), "apply")
                    else:
                        self.assertNotEqual(code, 0, output)
                        self.assertNotIn("apply", [row["argv"][0] for row in self.rows()])
                finally:
                    if status is None:
                        os.kill(pid, signal.SIGKILL)
                        os.waitpid(pid, 0)
                    os.close(terminal)

    def test_real_ordinary_owner_binds_exact_legacy_provider_operation(self):
        # Direct root output remains refused; public apply/destroy now acquire
        # an exact installed parent, not an environment bypass.
        role = self.owner_role_fixture()
        source = (FILES / "platform-ordinary-provider").read_text()
        source = source.replace('if os.geteuid() != 0:', 'if os.geteuid() != ' + str(os.getuid()) + ':')
        source = source.replace('WORK = "/var/lib/platform-ordinary-provider"', 'WORK = ' + repr(str(self.base / "ordinary")))
        ordinary = self.shelf / "sbin/platform-ordinary-provider"
        put(ordinary, source)
        refused = subprocess.run([sys.executable, "-I", str(ordinary), "apply", "tofu/console", SHA], input="yes\n", text=True, capture_output=True)
        def assert_native_refusal(result):
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(result.stderr.strip(), (
                "ordinary provider refused: ordinary owner requires its native sudo admission",
                "ordinary provider refused: native process observation unavailable or changed",
                "ordinary provider refused: unknown sudo alternative chain; native qualification required"))
            self.assertEqual(self.rows(), [])

        # This invocation uses the host's /proc and sudo alternatives. Missing
        # audit metadata and an unqualified sudo chain both require refusal.
        assert_native_refusal(refused)
        # Also exercise the known CI absence explicitly. Only the loginuid
        # read is unavailable; actual owner, process/argv/source/UID checks and
        # refusal path still run. This is not native-positive qualification.
        auditless = """original_read_text=Path.read_text
def auditless_read_text(path,*a,**kw):
    if str(path).startswith('/proc/') and path.name=='loginuid':
        raise FileNotFoundError('fixture kernel has no audit metadata')
    return original_read_text(path,*a,**kw)
Path.read_text=auditless_read_text
"""
        self.assertIn("def native_process(pid, ticks):", source)
        put(ordinary, source.replace("def native_process(pid, ticks):",
                                     auditless + "\ndef native_process(pid, ticks):", 1))
        no_audit = subprocess.run([sys.executable, "-I", str(ordinary),
                                   "apply", "tofu/console", SHA], input="yes\n", text=True, capture_output=True)
        assert_native_refusal(no_audit)
        self.assertEqual(no_audit.stderr.strip(),
                         "ordinary provider refused: native process observation unavailable or changed")
        source = stub_native_admission(source)
        # Native sudo/SSH account is a separate privileged host boundary; no
        # test environment variable grants it in production.
        put(self.shelf / "sbin/platform-ordinary-provider", source)
        # Invoke exact installed owner with a legitimate interactive form;
        # real low-level shell/source helper/provider and plan/prompt run.
        result = subprocess.run([str(self.tofu), "apply", "tofu/console", SHA], input="yes\n", text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("apply", [row["argv"][0] for row in self.rows()])
        self.events.unlink()
        provider = self.base / "bin/tofu"
        original = provider.read_text()
        # Wrong delete plan must stop before an applying child.
        denied = subprocess.run([str(self.tofu), "destroy-target", "tofu/console", "thing.example", SHA], input="yes\n", text=True, capture_output=True)
        self.assertNotEqual(denied.returncode, 0)
        self.assertNotIn("apply", [row["argv"][0] for row in self.rows()])
        self.events.unlink()
        provider.write_text(original.replace('print(' + chr(39) + '{"resource_changes":[]}' + chr(39) + ')', 'print(' + repr('{"resource_changes":[{"address":"thing.example","change":{"actions":["delete"]}}]}') + ')'))
        destroyed = subprocess.run([str(self.tofu), "destroy-target", "tofu/console", "thing.example", SHA], input="yes\n", text=True, capture_output=True)
        self.assertEqual(destroyed.returncode, 0, destroyed.stderr)
        self.assertEqual([row["argv"][0] for row in self.rows()], ["init", "plan", "show", "apply"])


    def ordinary_pipeline_fixture(self):
        """R2: actual main_source/load_env, synthetic credentials/provider only.

        Translate installed paths/UID and ancestor walks at the private test
        installation root; native SSH/sudo alone is the authentication boundary.
        Real receipts, manifests, sockets, floor decisions and parsing remain.
        Ledger writes only observe source success and credential use. The fake
        GitHub compare supplies ancestry responses, not floor decisions.
        """
        role = (FILES / "platform-role-self").read_text()
        role = role.replace('TOOLS = tools_root(__file__)', f'TOOLS = {str(self.shelf)!r}')
        role = role.replace('CONFIG = "/etc/arcforge/platform/runner.json"',
                            f'CONFIG = {str(self.base / "config.json")!r}')
        put(self.shelf / "sbin/platform-role-self", role)
        self.execution = self.base / "execution"
        self.execution.mkdir(mode=0o700)
        self.ledger = self.base / "pipeline.jsonl"
        self.credential_used = self.base / "credential-used"
        self.source_admitted = self.base / "source-admitted"
        self.provider_started = self.base / "private-provider.jsonl"
        self.compare_status = self.base / "compare-status"
        self.compare_status.write_text("ahead")
        self.hostile = dict(HOME=str(self.tree), XDG_CONFIG_HOME=str(self.tree / "xdg"),
                            XDG_DATA_HOME=str(self.tree / "data"), XDG_CACHE_HOME=str(self.tree / "cache"),
                            TF_CLI_ARGS="-no-color", TF_CLI_ARGS_plan="-var-file=/evil",
                            TF_CLI_ARGS_apply="-lock=false", TF_CLI_ARGS_custom="-chdir=/evil",
                            TF_DATA_DIR=str(self.tree / ".terraform"),
                            TF_PLUGIN_CACHE_DIR=str(self.tree / "plugins"),
                            TF_CLI_CONFIG_FILE=str(self.tree / "tofurc"), TF_WORKSPACE="other",
                            TF_VAR_kept="synthetic-wrapper-value", PLATFORM_TOFU_OLDER_COMMIT=SHA)
        (self.tree / "tofu/console/source-marker").write_text(SHA)
        self.refresh_installed_fixture_source()
        # These files exist only in the caller's checkout, not the snapshot.
        (self.tree / "tofu/console/backend_override.tf").write_text("# hostile checkout only\n")
        original = (FILES / "platform-tofu").read_text()
        shell = self.tofu.read_text()
        for name in ("trusted", "check_path", "root_tree", "load_env"):
            start = original.index(name + "() {")
            end = original.index("\n}\n", start) + 2
            shell = function(shell, name, original[start:end])
        # Keep ownership/mode checks, allowing system UID 0 outside our shelf.
        shell = shell.replace('local p owner mode', 'local p owner mode expected')
        shell = shell.replace('local top p owner perm bad=""', 'local top p owner perm expected bad=""')
        shell = shell.replace('    if [ "$owner" != 0 ] ||',
            f'    expected=0; case "$p" in {self.base}|{self.base}/*) expected={os.getuid()} ;; esac\n'
            '    if [ "$owner" != "$expected" ] ||')
        shell = shell.replace('[ "$p" = / ] && break', f'[ "$p" = / ] || [ "$p" = {self.base} ] && break')
        shell = shell.replace('! -uid 0', f'! -uid {os.getuid()}')
        shell = shell.replace(f'SOURCE_DIR={self.base}/sources', f'SOURCE_DIR={self.execution}')
        shell = shell.replace('SECRETS=/etc/arcforge/secrets/platform', f'SECRETS={self.base}/secrets')
        shell = shell.replace('SOPS_KEY=/etc/arcforge/secrets/sops/platform.agekey', f'SOPS_KEY={self.base}/synthetic.agekey')
        shell = shell.replace('CONFIG=/etc/arcforge/platform', f'CONFIG={self.base}/config')
        shell = shell.replace('credentials() { # <plan|apply> <stack name> <out file> [backend-only]',
            'credentials() { # <plan|apply> <stack name> <out file> [backend-only]\n'
            f"  printf '%s\\n' credentials >>{self.credential_used}\n")
        put(self.tofu, shell)
        for path, value in ((self.base / "secrets/apply/console.env",
                             "AWS_ACCESS_KEY_ID=synthetic-id\nAWS_SECRET_ACCESS_KEY=synthetic-secret\n"),
                            (self.base / "config/tofu-state/console.sops.yaml", "passphrase: ENC[fixture]\n"),
                            (self.base / "synthetic.agekey", "synthetic-key-not-an-age-key\n")):
            put(path, value); path.chmod(0o600)
        put(self.base / "bin/sops", f'''#!/usr/bin/python3
import json, sys
from pathlib import Path
assert Path({str(self.source_admitted)!r}).read_text() == {SHA!r}
with open({str(self.credential_used)!r}, "a") as out: out.write("sops\\n")
with open({str(self.ledger)!r}, "a") as out: out.write(json.dumps(dict(stage="credential")) + "\\n")
print("synthetic-state-passphrase")
''')
        source = (self.lib / "platform-tofu-source").read_text()
        needle = '    print(f"platform-tofu-source: main\'s code at {sha}", file=sys.stderr)'
        self.assertIn(needle, source)
        source = source.replace(needle,
            f'    with open({str(self.source_admitted)!r}, "w") as out: out.write(sha)\n'
            f'    with open({str(self.ledger)!r}, "a") as out: out.write(json.dumps(dict(stage="source", dest=dest)) + chr(10))\n' + needle)
        put(self.lib / "platform-tofu-source", source)
        put(self.lib / "platform-github-token", f'''from pathlib import Path
import json

def installation_token(permissions):
    assert not Path({str(self.credential_used)!r}).exists(), "ancestry ran after credential use"
    assert permissions == {{"contents": "read"}}
    return "synthetic"

def github(method, path, token):
    assert method == "GET" and token == "synthetic"
    assert path.startswith("/repos/arcforgelabs/platform/compare/") and path.endswith("...{SHA}?per_page=1")
    with open({str(self.ledger)!r}, "a") as out: out.write(json.dumps(dict(stage="compare", path=path)) + "\\n")
    return {{"status": Path({str(self.compare_status)!r}).read_text()}}
''')
        source = (FILES / "platform-ordinary-provider").read_text()
        source = source.replace('if os.geteuid() != 0:', f'if os.geteuid() != {os.getuid()}:')
        source = source.replace('WORK = "/var/lib/platform-ordinary-provider"', f'WORK = {str(self.base / "ordinary")!r}')
        source = stub_native_admission(source)
        put(self.shelf / "sbin/platform-ordinary-provider", source)
        # Execute the private provider by pathname, not via an interpreter, so
        # executable-mount permission is part of the actual positive proof.
        private = f'''#!/usr/bin/python3
import json, os, sys
from pathlib import Path
assert Path("source-marker").read_text() == {SHA!r}
assert os.environ["AWS_ACCESS_KEY_ID"] == "synthetic-id"
assert os.environ["AWS_SECRET_ACCESS_KEY"] == "synthetic-secret"
assert os.environ["TF_VAR_state_passphrase"] == "synthetic-state-passphrase"
with open({str(self.provider_started)!r}, "a") as out:
    out.write(json.dumps(dict(argv=sys.argv, cwd=os.getcwd(), env={{k:v for k,v in os.environ.items() if k.startswith(("TF_", "XDG_")) or k == "HOME"}})) + "\\n")
'''
        put(self.base / "bin/tofu", f'''#!/usr/bin/python3
import json, os, subprocess, sys
from pathlib import Path
assert Path({str(self.credential_used)!r}).exists()
assert Path("source-marker").read_text() == {SHA!r}
with open({str(self.events)!r}, "a") as out:
    out.write(json.dumps(dict(argv=sys.argv[1:], cwd=os.getcwd(), files=sorted(os.listdir()),
        env={{k:v for k,v in os.environ.items() if k.startswith(("TF_", "XDG_")) or k == "HOME"}})) + "\\n")
if sys.argv[1] == "init":
    provider = Path(".terraform/providers/private-provider")
    provider.parent.mkdir(parents=True)
    provider.write_text({private!r}); provider.chmod(0o700)
if sys.argv[1] in ("plan", "apply"):
    subprocess.run(["./.terraform/providers/private-provider", sys.argv[1]], check=True)
if sys.argv[1] == "plan":
    Path(next(a[5:] for a in sys.argv if a.startswith("-out="))).write_text("saved-plan")
if sys.argv[1] == "apply": assert Path(sys.argv[-1]).read_text() == "saved-plan"
if sys.argv[1] == "show":
    print(json.dumps({{"resource_changes":[{{"address":"thing.example","change":{{"actions":["delete"]}}}}]}}))
''')

    def pipeline_run(self, mode="apply", *, registered=False, answer="yes", sha=SHA, stack="tofu/console"):
        args = [mode, stack, *(["thing.example"] if mode == "destroy-target" else []), sha]
        self.checkout_before = self.caller_checkout_contents()
        env = dict(PATH="/usr/bin:/bin", LANG="C.UTF-8", **self.hostile)
        env.pop("PLATFORM_JOB_CONTEXT", None)
        if registered:
            # Present hostile env directly at the real registered shell to
            # prove main_source separately from actual main's clean env. This
            # uses the existing owner harness, not a production env grant.
            self.owner = self.shelf / "sbin/platform-ordinary-provider"
            body = f'''def native_admission(argv): pass # fixture native authentication only
if __name__ == "__main__":
    import tempfile
    approved = job.load({str(self.lib / "platform-approved-source")!r}, "pipeline_installed_source")
    with tempfile.TemporaryDirectory(dir={str(self.base)!r}) as dest:
        approved.checkout(SHA, dest)
        with job.start(__file__, SHA, dest, authority="installed") as context:
            result = context.run([TOFU, *sys.argv[1:]], cwd=dest, env={env!r}, input={answer + chr(10)!r}, text=True, capture_output=True)
            print(result.stdout, end="")
            print(result.stderr, end="", file=sys.stderr)
            sys.exit(result.returncode)
'''
            return self.run_owner(body, args=args, timeout=30)
        return subprocess.run([str(self.tofu), *args], cwd=self.tree, env=env, input=answer + "\n",
                              capture_output=True, text=True, timeout=30)

    def caller_checkout_contents(self):
        return [(str(p.relative_to(self.tree)), p.is_dir(), None if p.is_dir() else p.read_bytes())
                for p in sorted(self.tree.rglob("*"))]

    def clear_pipeline_events(self):
        for path in (self.events, self.ledger, self.credential_used, self.source_admitted, self.provider_started):
            path.unlink(missing_ok=True)

    def assert_pipeline_stopped(self, result, reason):
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(reason, result.stderr)
        self.assertFalse(self.credential_used.exists(), result.stderr)
        self.assertFalse(self.source_admitted.exists(), result.stderr)
        self.assertEqual(self.rows(), [], result.stderr)
        self.assertFalse(self.provider_started.exists(), result.stderr)

    def assert_pipeline_admitted(self, result, mode, *, kept=False):
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"runs main's code at {SHA}, not the caller's checkout", result.stderr)
        rows = self.rows()
        self.assertEqual([r["argv"][0] for r in rows],
                         ["init", "plan", *(["show"] if mode == "destroy-target" else []), "apply"])
        self.assertEqual(self.credential_used.read_text().splitlines(), ["sops", "credentials"])
        stages = [json.loads(row)["stage"] for row in self.ledger.read_text().splitlines()]
        self.assertLess(stages.index("source"), stages.index("credential"))
        started = [json.loads(row) for row in self.provider_started.read_text().splitlines()]
        self.assertEqual([r["argv"][1] for r in started], ["plan", "apply"])
        for row in rows + started:
            cwd = Path(row["cwd"])
            self.assertEqual(cwd.parent.name, "tofu")
            self.assertEqual(cwd.parent.parent.name, "tree")
            self.assertEqual(cwd.parent.parent.parent.parent, self.execution)
            self.assertFalse(cwd.exists(), "private executable source survived cleanup")
            expected = dict(HOME="/root", TF_IN_AUTOMATION="1", TF_VAR_state_passphrase="synthetic-state-passphrase")
            if kept: expected["TF_VAR_kept"] = "synthetic-wrapper-value"
            self.assertEqual(row["env"], expected)
        self.assertNotIn("backend_override.tf", rows[0]["files"])
        self.assertEqual((self.base / "applied/console").read_text().strip(), SHA)
        self.assertEqual((self.base / "applied").stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.execution.stat().st_mode & 0o777, 0o700)
        self.assertEqual(list(self.execution.iterdir()), [])
        if (self.base / "ordinary").exists(): self.assertEqual(list((self.base / "ordinary").iterdir()), [])
        # The public shell allocates scratch before exec-ing the owner. Its
        # pre-existing empty trampoline directory has no credentials; nested
        # credential scratch and executable source must be removed completely.
        for path in self.base.glob("scratch.*"):
            self.assertEqual(list(path.iterdir()), [], "credential scratch survived")
        self.assertEqual(self.caller_checkout_contents(), self.checkout_before,
                         "the caller checkout or its hostile HOME/XDG paths changed")

    def test_ordinary_pipeline_actual_main_environment_credentials_and_executable_source(self):
        self.ordinary_pipeline_fixture()
        for mode in ("apply", "destroy-target"):
            with self.subTest(mode=mode):
                self.clear_pipeline_events()
                self.assertFalse(os.statvfs(self.execution).f_flag & os.ST_NOEXEC,
                                 "positive execution fixture needs an executable filesystem")
                (self.execution / "console.killed").mkdir()
                other = self.execution / "console-other.kept"; other.mkdir()
                result = self.pipeline_run(mode)
                self.assertFalse((self.execution / "console.killed").exists())
                self.assertTrue(other.is_dir()); other.rmdir()
                self.assert_pipeline_admitted(result, mode)

    def test_ordinary_pipeline_registered_shell_sanitizes_hostile_environment(self):
        self.ordinary_pipeline_fixture()
        for mode in ("apply", "destroy-target"):
            with self.subTest(mode=mode):
                self.clear_pipeline_events()
                self.assert_pipeline_admitted(self.pipeline_run(mode, registered=True), mode, kept=True)

    def test_gateway_receipt_wraps_approved_writes_under_stack_lock(self):
        self.ordinary_pipeline_fixture()
        stack = "prod-forge-gateway"
        put(self.tree / "tofu" / stack / "source-marker", SHA)
        self.refresh_installed_fixture_source()
        for folder, suffix in (("secrets/apply", ".env"), ("config/tofu-state", ".sops.yaml")):
            directory = self.base / folder
            shutil.copyfile(directory / ("console" + suffix), directory / (stack + suffix))
            (directory / (stack + suffix)).chmod(0o600)
        put(self.base / "secrets/gateway-state-receipt.json", "{}\n")
        pending = self.base / "applied/gateway-state-receipt"
        put(self.lib / "platform-gateway-state-receipt", f'''#!/usr/bin/python3
import fcntl, json, sys
from pathlib import Path
with open({str(self.locks / (stack + ".lock"))!r}, "rb") as lock:
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        pass
    else:
        raise AssertionError("receipt helper called outside stack lock")
with open({str(self.events)!r}, "a") as out:
    out.write(json.dumps({{"argv": sys.argv[1:]}}) + chr(10))
''')
        for mode in ("apply", "destroy-target"):
            with self.subTest(mode=mode):
                self.clear_pipeline_events()
                declined = self.pipeline_run(mode, answer="no", stack="tofu/" + stack)
                self.assertNotEqual(declined.returncode, 0)
                self.assertFalse({"prepare", "apply", "finish"} & {row["argv"][0] for row in self.rows()})
                self.clear_pipeline_events()
                result = self.pipeline_run(mode, stack="tofu/" + stack)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual([row["argv"][0] for row in self.rows()][-3:], ["prepare", "apply", "finish"])
                self.clear_pipeline_events()
                pending.mkdir()
                try:
                    self.assert_pipeline_stopped(self.pipeline_run(mode, stack="tofu/" + stack),
                                                 "prior gateway state capture unresolved")
                finally:
                    pending.rmdir()

    def test_ordinary_pipeline_state_floor_before_credentials(self):
        self.ordinary_pipeline_fixture()
        floor = self.base / "applied/console"; floor.parent.mkdir(mode=0o700)
        for mode in ("apply", "destroy-target"):
            for status, last in (("behind", "b" * 40), ("identical", SHA), ("ahead", "b" * 40), ("diverged", "b" * 40)):
                with self.subTest(mode=mode, status=status):
                    self.clear_pipeline_events(); floor.write_text(last + "\n")
                    self.compare_status.write_text(status)
                    result = self.pipeline_run(mode)
                    if status in ("behind", "diverged"):
                        self.assert_pipeline_stopped(result, "not ahead of")
                        self.assertEqual(floor.read_text().strip(), last)
                    else:
                        self.assert_pipeline_admitted(result, mode)
                    stages = [json.loads(r)["stage"] for r in self.ledger.read_text().splitlines()] if self.ledger.exists() else []
                    self.assertEqual("compare" in stages, last != SHA)

    def test_ordinary_pipeline_rejects_unsafe_source_directory_before_credentials(self):
        self.ordinary_pipeline_fixture()
        for kind in ("open", "symlink"):
            for mode in ("apply", "destroy-target"):
                with self.subTest(kind=kind, mode=mode):
                    self.clear_pipeline_events()
                    if kind == "open": self.execution.chmod(0o755)
                    else: self.execution.rmdir(); self.execution.symlink_to(self.base / "sources", target_is_directory=True)
                    try:
                        self.assert_pipeline_stopped(self.pipeline_run(mode),
                            "must be root:root 0700" if kind == "open" else "missing or not a directory")
                    finally:
                        if kind == "symlink": self.execution.unlink(); self.execution.mkdir(mode=0o700)
                        else: self.execution.chmod(0o700)

    def test_ordinary_pipeline_rejects_real_noexec_mount_before_credentials(self):
        self.ordinary_pipeline_fixture()
        # Never mount/remount or simulate statvfs: use an existing writable
        # noexec filesystem, otherwise explicitly report missing capacity.
        parent = next((p for p in (Path(f"/run/user/{os.getuid()}"), Path("/run/lock"), Path("/dev/shm"))
                       if p.is_dir() and os.access(p, os.W_OK) and os.statvfs(p).f_flag & os.ST_NOEXEC), None)
        if parent is None: self.skipTest("no private writable noexec filesystem available")
        with tempfile.TemporaryDirectory(prefix="pj-noexec-", dir=parent) as folder:
            noexec = Path(folder); noexec.chmod(0o700)
            put(self.tofu, self.tofu.read_text().replace(f"SOURCE_DIR={self.execution}", f"SOURCE_DIR={noexec}"))
            for mode in ("apply", "destroy-target"):
                with self.subTest(mode=mode):
                    self.clear_pipeline_events()
                    self.assert_pipeline_stopped(self.pipeline_run(mode), "on a noexec mount")
                    self.assertEqual(list(noexec.iterdir()), [])

    def test_ordinary_pipeline_invalid_source_missing_stack_and_declined_plan(self):
        self.ordinary_pipeline_fixture()
        for mode in ("apply", "destroy-target"):
            for sha in ("main", "codex/branch", "aaaaaaa", "c" * 40):
                with self.subTest(mode=mode, sha=sha):
                    self.clear_pipeline_events()
                    self.assert_pipeline_stopped(self.pipeline_run(mode, sha=sha), "ordinary provider refused")
            self.clear_pipeline_events()
            result = subprocess.run([str(self.tofu), mode, "tofu/console", *(["thing.example"] if mode == "destroy-target" else [])],
                                    text=True, capture_output=True)
            self.assert_pipeline_stopped(result, "invalid ordinary provider argv")
            put(self.tree / "tofu/absent/main.tf", "# checkout only\n")
            self.clear_pipeline_events()
            result = self.pipeline_run(mode, stack="tofu/absent")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("has no tofu/absent", result.stderr)
            self.assertFalse(self.credential_used.exists())
            self.assertFalse(self.provider_started.exists())
            self.clear_pipeline_events()
            floor = self.base / "applied/console"; floor.write_text("b" * 40 + "\n")
            result = self.pipeline_run(mode, answer="no")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("not applied" if mode == "apply" else "not destroyed", result.stderr)
            self.assertNotIn("apply", [r["argv"][0] for r in self.rows()])
            self.assertEqual(floor.read_text().strip(), "b" * 40)
            self.assertEqual(list(self.execution.iterdir()), [])
            for path in self.base.glob("scratch.*"):
                self.assertEqual(list(path.iterdir()), [], "credential scratch survived")

    def test_ordinary_pipeline_lock_wait_then_executes_and_private_lock_modes(self):
        import fcntl
        import select
        self.ordinary_pipeline_fixture()
        state = self.locks / "console.lock"
        self.checkout_before = self.caller_checkout_contents()
        with state.open("w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            child = subprocess.Popen([str(self.tofu), "apply", "tofu/console", SHA],
                                     cwd=self.tree, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                before = b""
                deadline = time.monotonic() + 15
                while b"waiting: another run on this stack holds" not in before:
                    self.assertLess(time.monotonic(), deadline, before.decode())
                    ready, _, _ = select.select([child.stderr], [], [], 0.2)
                    if ready:
                        chunk = os.read(child.stderr.fileno(), 65536)
                        self.assertTrue(chunk, before.decode()); before += chunk
                self.assertFalse(self.credential_used.exists())
                self.assertFalse(self.provider_started.exists())
                fcntl.flock(held, fcntl.LOCK_UN)
                out, err = child.communicate(b"yes\n", timeout=30)
                result = subprocess.CompletedProcess(child.args, child.returncode, out.decode(), (before + err).decode())
                self.assertIn("got " + str(state), result.stderr)
                self.assert_pipeline_admitted(result, "apply")
            finally:
                if child.poll() is None: child.kill(); child.communicate()
                child.stdin.close(); child.stdout.close(); child.stderr.close()
        for path in (state, self.locks / "gateway-role.lock"):
            self.assertEqual(path.stat().st_uid, os.getuid())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_ordinary_pipeline_destroy_address_validation_before_credentials(self):
        self.ordinary_pipeline_fixture()
        for address, valid in (
                ('linode_instance.monitoring', True),
                ('module.gateway["c0test"].module.host.linode_instance.gateway', True),
                ('module.edge.cloudflare_dns_record.gateway["x.arcforge.space"]', True),
                ('keycloak_organization.golden_test[0]', True),
                ('keycloak_organization.golden_test[*]', False), ('keycloak_organization.golden_test[00]', False),
                ('keycloak_organization.golden_test[0', False), ('module.gateway[0]', False),
                ('module.gateway[*].linode_instance.gateway', False), ('module..x.y', False),
                ('linode_instance.gateway; id', False), ('module.gateway["c0test"]', False), ('-target=x.y', False)):
            with self.subTest(address=address):
                self.clear_pipeline_events()
                run = subprocess.run([str(self.tofu), "destroy-target", "tofu/console", address, SHA],
                                     cwd=self.tree, input="no\n", text=True, capture_output=True, timeout=30)
                self.assertNotEqual(run.returncode, 0)
                if valid:
                    self.assertNotIn("the address must look like", run.stderr)
                    self.assertIn("not exactly one delete", run.stderr)
                    self.assertEqual([r["argv"][0] for r in self.rows()], ["init", "plan", "show"])
                else:
                    self.assert_pipeline_stopped(run, "the address must look like")
                self.assertFalse(any(r["argv"][0] == "apply" for r in self.rows()))

    def test_ordinary_pipeline_registered_unattended_output_and_unowned_modes_refuse(self):
        self.ordinary_pipeline_fixture()
        provider = self.base / "bin/tofu"
        with provider.open("a") as stream:
            stream.write('\nif sys.argv[1:] == ["output", "-json"]: print(\'{"k":{"value":"v"}}\')\n')
        dest = self.base / "output-copy"
        result = self.run_owner(f'''
with job.start(__file__, SHA, authority="installed") as context:
    copied = context.run([SOURCE, SHA, {str(dest)!r}], cwd=TREE, capture_output=True)
    assert copied.returncode == 0, copied.stderr
    context.bind_source({str(dest)!r})
    r = context.run([TOFU, "output", "tofu/console"], cwd={str(dest)!r}, stdin=subprocess.DEVNULL, capture_output=True)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == {{"k":{{"value":"v"}}}}, r.stdout
    try:
        extra = context.run([TOFU, "output", "tofu/console", "extra"], cwd={str(dest)!r}, stdin=subprocess.DEVNULL, capture_output=True)
    except ValueError: pass
    else: assert extra.returncode != 0, "extra output argv admitted"
''')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([r["argv"] for r in self.rows()],
                         [["init", "-input=false", "-lockfile=readonly", "-no-color"], ["output", "-json"]])
        self.assertEqual(self.credential_used.read_text().splitlines(), ["sops", "credentials"])
        for args in (["output", "tofu/console"], ["tofu", "tofu/console", "output", "-json"]):
            self.clear_pipeline_events()
            run = subprocess.run([str(self.tofu), *args], cwd=self.tree, stdin=subprocess.DEVNULL,
                                 env=dict(PATH="/usr/bin:/bin", PLATFORM_TOFU_JOB="reviewed-apply"),
                                 capture_output=True, text=True)
            self.assert_pipeline_stopped(run, "no live installed parent")
        # A writable source member cannot reach credentials even for a live
        # registered owner. This is enforced by the real source-copy manifest
        # before root_tree, not the retired ambient-root/TTY heuristic.
        (dest / "tofu/console/main.tf").chmod(0o666)
        self.clear_pipeline_events()
        result = self.run_owner(f'''
try:
    job.start(__file__, SHA, {str(dest)!r}, authority="installed")
except ValueError as reason:
    assert "custody" in str(reason), reason
else: raise AssertionError("writable source admitted")
''')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.credential_used.exists())
        self.assertEqual(self.rows(), [])

    def test_composed_vultr_identity_owner_registered_output_and_real_placement(self):
        self.composed_claims = True
        put(self.tree / "tofu/vultr-identities/main.tf", "# synthetic installed identity stack\n")
        self.refresh_installed_fixture_source()
        secrets = self.base / "identity-secrets"
        placement, keys = {}, {}
        for identity, file, name in (("customers-read", "plan/customers.env", "TF_VAR_vultr_api_key"), ("customers", "apply/customers.env", "VULTR_API_KEY")):
            target = secrets / file
            put(target, "AWS_ACCESS_KEY_ID=fixture\n")
            target.chmod(0o600)
            placement[identity] = dict(env_file=file, env_name=name)
            keys[identity] = "K" * 36
        provider = self.base / "bin/tofu"
        source = provider.read_text()
        source = source.replace('"build_service_token":', '"placement": {"value": ' + repr(placement) + '}, "api_keys": {"value": ' + repr(keys) + '}, "build_service_token":')
        provider.write_text(source)
        helper = (FILES.parents[3] / "scripts/vultr/place-keys").read_text()
        helper = helper.replace('SECRETS = "/etc/arcforge/secrets/platform"', 'SECRETS = ' + repr(str(secrets)))
        helper = helper.replace('st.st_uid != 0', 'st.st_uid != ' + str(os.getuid())).replace('fst.st_uid != 0', 'fst.st_uid != ' + str(os.getuid()))
        put(self.shelf / "sbin/vultr-place-keys", helper)
        result = self.actual_owner_main("platform-order-setup", ["vultr-keys", SHA])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([r["argv"][0] for r in self.rows()], ["init", "output"])
        for item in placement.values():
            self.assertIn(item["env_name"] + "=" + "K" * 36, (secrets / item["env_file"]).read_text())
        self.assertNotIn("K" * 36, result.stdout + result.stderr)
        # The previous standalone --commit/--only/--to interface uses the
        # same installed parent and fixed-state output, not direct helpers.
        ordinary = (FILES / "platform-ordinary-provider").read_text()
        ordinary = ordinary.replace('if os.geteuid() != 0:', 'if os.geteuid() != ' + str(os.getuid()) + ':')
        ordinary = ordinary.replace('WORK = "/var/lib/platform-ordinary-provider"', 'WORK = ' + repr(str(self.base / "ordinary")))
        ordinary = stub_native_admission(ordinary)
        put(self.shelf / "sbin/platform-ordinary-provider", ordinary)
        borrowed = secrets / "apply/retire.env"
        put(borrowed, "AWS_ACCESS_KEY_ID=fixture\n"); borrowed.chmod(0o600)
        standalone = subprocess.run([sys.executable, "-I", str(self.shelf / "sbin/vultr-place-keys"), "--commit", SHA, "--only", "customers", "--to", "apply/retire.env"], text=True, capture_output=True)
        self.assertEqual(standalone.returncode, 0, standalone.stderr)
        self.assertIn("VULTR_API_KEY=" + "K" * 36, borrowed.read_text())
        self.assertNotIn("K" * 36, standalone.stdout + standalone.stderr)
        before = borrowed.read_bytes()
        selected = subprocess.run([sys.executable, "-I", str(self.shelf / "sbin/vultr-place-keys"), "--dry-run", "--only", "customers", "--to", "apply/retire.env"], cwd=self.base, text=True, capture_output=True)
        self.assertEqual(selected.returncode, 0, selected.stderr)
        self.assertEqual(borrowed.read_bytes(), before)
        self.assertNotIn("K" * 36, selected.stdout + selected.stderr)




    def test_composed_warp_dispatch_owner_single_real_window_claim(self):
        self.composed_claims = True
        self.test_warp_profile_actual_main_uses_registered_selected_saved_plan()

    def test_composed_environment_dispatch_owner_single_real_window_claim(self):
        self.composed_claims = True
        self.test_environment_actual_main_registered_plan_apply_and_reconcile()

    def test_console_actual_main_output_helper_job_shell_and_credential_stdin(self):
        placed = self.base / "placed"
        put(self.shelf / "sbin/place-key", f'#!/usr/bin/python3\nimport sys\nfrom pathlib import Path\nPath({str(placed)!r}).write_bytes(sys.stdin.buffer.read())\n')
        run = self.actual_owner_main("platform-console", ["runner-token", SHA])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(placed.read_text()), {"client_id": "fixture.access", "client_secret": "fixture-secret"})
        self.assertEqual([r["argv"][0] for r in self.rows()], ["init", "output"])
        self.assertNotIn("fixture-secret", run.stdout + run.stderr)

    def test_workstation_actual_main_stack_keys_job_shell_and_private_cleanup(self):
        put(self.tree / "tofu/tailscale/devices.yaml", 'devices:\n  ws-1:\n    joined: true\n    jobs: [crabbox-serve]\n')
        (self.tree / "ansible").mkdir()
        put(self.base / "bin/ansible-playbook", '#!/bin/sh\nexit 0\n')
        self.refresh_installed_fixture_source()
        run = self.actual_owner_main("platform-workstation", ["apply", "ws-1", SHA, "crabbox-serve"])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual([r["argv"][0] for r in self.rows()], ["init", "output"])
        self.assertFalse((self.base / "platform-workstation-work" / SHA / "keys.json").exists())

    def haven_fixture(self):
        root = FILES.parents[3]
        for rel in ("ansible/playbooks/openbao-operator-client-haven.yml", "ansible/inventory/hosts.yml", "scripts/gateway/operator-client.py"):
            put(self.tree / rel, (root / rel).read_text())
        put(self.base / "bin/ansible-playbook", "#!/usr/bin/python3 -I\nimport os,sys,json,time\nfrom pathlib import Path\n" +
            "with open(" + repr(str(self.events)) + ", 'a') as f: f.write(json.dumps(dict(argv=sys.argv[1:],cwd=os.getcwd(),env=sorted(os.environ)))+'\\n')\ntime.sleep(.4)\n")
        self.refresh_installed_fixture_source()

    def test_haven_actual_main_fixed_job_and_exact_window(self):
        self.haven_fixture()
        self.composed_claims = True
        for step in ("operator-client-haven", "operator-client-haven-check"):
            run = self.actual_owner_main("platform-openbao", [step, SHA])
            self.assertEqual(run.returncode,0,run.stderr)
        rows=self.rows()
        self.assertEqual(len(rows),2)
        for row,check in zip(rows,(False,True)):
            self.assertEqual(row['argv'],['-i','inventory/hosts.yml','playbooks/openbao-operator-client-haven.yml','--limit','prod-arc-haven']+(['--check','--diff'] if check else []))
            self.assertTrue(row['cwd'].endswith('/src/'+SHA+'/ansible'))
            self.assertNotIn('SOPS_AGE_KEY_FILE',row['env'])
        self.assertFalse((self.base/'platform-openbao-work/out').exists())

    def test_haven_child_lifetime_and_missing_installation_are_not_bypassed(self):
        self.haven_fixture()
        # A missing installation receipt blocks the ACTUAL owner before the
        # Ansible runtime, even if the selected owner/leaf bytes exist.
        receipt=Path(str(self.store)+".json")
        saved=receipt.read_bytes();receipt.unlink()
        denied=self.actual_owner_main("platform-openbao",["operator-client-haven",SHA])
        self.assertNotEqual(denied.returncode,0)
        self.assertEqual(self.rows(),[])
        receipt.write_bytes(saved)
        self.owner=self.shelf/"sbin/platform-openbao"
        pidfile=self.base/"haven-child-pid"
        put(self.base/"bin/ansible-playbook", "#!/usr/bin/python3 -I\nimport os,time\nfrom pathlib import Path\nPath("+repr(str(pidfile))+").write_text(str(os.getpid()))\nwhile True:time.sleep(.1)\n")
        put(self.owner,self.prelude+'\nwith job.start(__file__,SHA,TREE,authority="installed") as context:\n    context.run_haven_client("operator-client-haven")\n')
        parent=subprocess.Popen([sys.executable,"-I",str(self.owner),"operator-client-haven",SHA],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            end=time.monotonic()+5
            while not pidfile.exists() and time.monotonic()<end:time.sleep(.02)
            self.assertTrue(pidfile.exists())
            pid=int(pidfile.read_text())
            time.sleep(.3) # guardian handshake, before terminating only this fixture owner
            parent.kill();parent.communicate(timeout=5)
            end=time.monotonic()+5
            while time.monotonic()<end:
                if process_has_exited(pid):
                    break
                time.sleep(.03)
            else:self.fail("Haven Ansible child outlived its owner")
        finally:
            if parent.poll() is None:parent.kill()
            parent.communicate(timeout=5)

    def haven_startup_case(self, phase):
        """Only fixture scheduling changes; installed gate/guard remain real."""
        import ctypes
        libc=ctypes.CDLL(None,use_errno=True);prior=ctypes.c_int()
        self.assertEqual(libc.prctl(37,ctypes.byref(prior),0,0,0),0) # GET_CHILD_SUBREAPER
        self.assertEqual(libc.prctl(36,1,0,0,0),0)
        self.haven_fixture();self.owner=self.shelf/"sbin/platform-openbao"
        effect=self.base/'forbidden-effect';child_pid=self.base/'startup-child-pid'
        reached=self.base/'startup-phase';released=self.base/'release-delayed-guard'
        for path in (effect,child_pid,reached,released):
            if path.exists():path.unlink()
        put(self.base/'bin/ansible-playbook',"#!/usr/bin/python3 -I\nfrom pathlib import Path\nPath("+repr(str(effect))+").write_text('effect')\n")
        if phase=='eof':
            source=self.helper.read_text()
            self.assertIn('os.write(gate_write, b"1")',source)
            self.helper.write_text(source.replace('os.write(gate_write, b"1")','pass # fixture pipe closes with no release byte'))
        if phase=='before-ready':
            source=self.helper.read_text()
            needle='def guard(owner, owner_ticks, child, child_ticks):'
            delay="\n    Path("+repr(str(reached))+").write_text(str(os.getpid()))\n    while not Path("+repr(str(released))+").exists(): time.sleep(.01)"
            self.helper.write_text(source.replace(needle,needle+delay))
        body=self.prelude+f'''
real_popen=job.subprocess.Popen
def scheduled(command,**kwargs):
    if len(command)>3 and command[3]=='guard':
        if {phase!r}=='start-failure':raise OSError('fixture guardian start failure')
        if {phase!r}=='before-fork':
            Path({str(reached)!r}).write_text('before guardian fork')
            time.sleep(30)
    child=real_popen(command,**kwargs)
    if len(command)>3 and command[3]=='haven-start':Path({str(child_pid)!r}).write_text(str(child.pid))
    return child
job.subprocess.Popen=scheduled
with job.start(__file__,SHA,TREE,authority='installed') as context:
    sys.exit(context.run_haven_client('operator-client-haven').returncode)
'''
        put(self.owner,body)
        parent=subprocess.Popen([sys.executable,'-I',str(self.owner),'operator-client-haven',SHA],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        adopted=[]
        try:
            if phase not in ('start-failure','eof'):
                end=time.monotonic()+8
                while not reached.exists() and parent.poll() is None and time.monotonic()<end:time.sleep(.01)
                self.assertTrue(reached.exists(),'startup phase not reached')
                self.assertFalse(effect.exists(),'Ansible executed before guardian ready')
                parent.kill();parent.wait(timeout=5)
                released.write_text('owner dead')
            out,err=parent.communicate(timeout=8)
            self.assertNotEqual(parent.returncode,0,(out,err))
            self.assertTrue(child_pid.exists())
            adopted.append(int(child_pid.read_text()))
            if phase=='before-ready':adopted.append(int(reached.read_text()))
            for pid in adopted:
                end=time.monotonic()+5
                while time.monotonic()<end:
                    try:done,_=os.waitpid(pid,os.WNOHANG)
                    except ChildProcessError:break
                    if done:break
                    time.sleep(.01)
                else:self.fail('startup fixture child did not exit/reap')
            self.assertFalse(effect.exists(),'Ansible made an effect after startup owner death/failure')
        finally:
            if parent.poll() is None:parent.kill()
            parent.communicate(timeout=5)
            released.write_text('cleanup')
            for pid in adopted:
                try:os.kill(pid,9)
                except ProcessLookupError:pass
                try:os.waitpid(pid,0)
                except ChildProcessError:pass
            libc.prctl(36,prior.value,0,0,0)

    def test_haven_owner_death_before_guard_fork_or_ready_never_executes(self):
        for phase in ('before-fork','before-ready'):
            with self.subTest(phase=phase):self.haven_startup_case(phase)

    def test_haven_guardian_start_failure_never_executes(self):
        self.haven_startup_case('start-failure')

    def test_haven_startup_pipe_eof_never_executes(self):
        self.haven_startup_case('eof')

    def test_haven_job_refuses_wrong_owner_args_cwd_options_and_source(self):
        self.haven_fixture()
        self.owner = self.shelf / "sbin/platform-openbao"
        run=self.run_owner('''
with job.start(__file__,SHA,TREE,authority="installed") as context:
    cases=(lambda:context.run_haven_client("agent"),
           lambda:context.run(job.haven_command("operator-client-haven")+["--tags","anything"],cwd=TREE,_haven=True),
           lambda:context.run(job.haven_command("operator-client-haven"),cwd=TREE,_haven=True),
           lambda:context.run(job.haven_command("operator-client-haven"),cwd=TREE+"/ansible",env={"PYTHONPATH":"/tmp"},_haven=True))
    for case in cases:
        try:case()
        except ValueError:pass
        else:raise RuntimeError("alternate Ansible invocation admitted")
    Path(TREE,"scripts/gateway/operator-client.py").write_text("unapproved")
    try:context.run_haven_client("operator-client-haven")
    except ValueError:pass
    else:raise RuntimeError("mutated full-tree source admitted")
''',args=["operator-client-haven",SHA])
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertEqual(self.rows(),[])
        (self.tree/"scripts/gateway/operator-client.py").write_text((self.store/"scripts/gateway/operator-client.py").read_text())
        self.owner = self.shelf / "sbin/platform-reviewed-apply"
        run=self.run_owner('''
with job.start(__file__,SHA,TREE,authority="installed") as context:
    try:context.run_haven_client("operator-client-haven")
    except ValueError:pass
    else:raise RuntimeError("other owner ran Haven play")
''')
        self.assertEqual(run.returncode,0,run.stderr) # exact method rejects another installed owner
        self.assertEqual(self.rows(),[])

    def test_c0test_actual_owner_destructive_claim_and_plan_no_go(self):
        self.composed_claims=True
        effect="""
def c0test_rebuild(dest,preview=False):
    with open(EVENT_FILE,"a") as f:f.write(json.dumps(dict(argv=["rebuild-plan" if preview else "rebuild"],cwd=dest))+"\\n")
    return 0
""".replace("EVENT_FILE",repr(str(self.events)))
        for mode in ("c0test-rebuild-plan","c0test-rebuild"):
            run=self.actual_owner_main("platform-reviewed-apply",[mode,SHA],extra=effect)
            self.assertEqual(run.returncode,0,run.stderr)
        self.assertEqual([r['argv'][0] for r in self.rows()],["rebuild-plan","rebuild"])

    def test_reset_actual_main_exact_id_owner_claim_and_read_modes(self):
        self.composed_claims = True
        extra = """
def c0test_reset(dest, preview=False, ident=None, view=False):
    assert os.path.basename(dest) == "tree"
    assert _JOB is not None
    with open(EVENT_FILE, "a") as stream:
        stream.write(json.dumps(dict(argv=["preview" if preview else "reset", ident])) + "\\n")
    return 0
def c0test_reset_reconcile(dest, ident):
    assert _JOB is not None
    with open(EVENT_FILE, "a") as stream:
        stream.write(json.dumps(dict(argv=["reconcile", ident])) + "\\n")
    return 0
""".replace("EVENT_FILE", repr(str(self.events)))
        for args in (["c0test-reset-plan", SHA], ["c0test-reset", SHA, "b"*64],
                     ["c0test-reset-reconcile", SHA, "b"*64]):
            result = self.actual_owner_main("platform-reviewed-apply", args, extra=extra)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([r["argv"][0] for r in self.rows()], ["preview", "reset", "reconcile"])

    def test_reset_reconcile_retained_installed_ancestor_keeps_trust_not_newer_floor(self):
        original = self.owner_role_fixture
        def role_fixture():
            role = original()
            with role.open("a") as stream:
                stream.write("\ndef not_older(*a, **kw): raise Refused('newer source is installed')\n")
            return role
        self.owner_role_fixture = role_fixture
        # Current tools moved forward; the older successful snapshot remains.
        put(self.shelf / "installed-tools.json", json.dumps({"source": "c"*40}))
        extra = """
def c0test_reset_reconcile(dest, ident):
    with open(EVENT_FILE, "a") as stream:
        stream.write(json.dumps(dict(argv=["reconcile", ident])) + "\\n")
    return 0
def c0test_reset(*args, **kwargs):
    raise AssertionError("old plan/apply reached effect body")
""".replace("EVENT_FILE", repr(str(self.events)))
        run = self.actual_owner_main("platform-reviewed-apply", ["c0test-reset-reconcile", SHA, "b"*64], extra=extra)
        self.assertEqual(run.returncode, 0, run.stderr)
        for args in (["c0test-reset-plan", SHA], ["c0test-reset", SHA, "b"*64]):
            run = self.actual_owner_main("platform-reviewed-apply", args, extra=extra)
            self.assertNotEqual(run.returncode, 0)
        self.assertEqual([r["argv"][0] for r in self.rows()], ["reconcile"])
        # A retained selector is not proof without its successful-install receipt.
        Path(str(self.store) + ".json").unlink()
        run = self.actual_owner_main("platform-reviewed-apply", ["c0test-reset-reconcile", SHA, "b"*64], extra=extra)
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(len(self.rows()), 1)

    def test_reset_reconcile_still_checks_main_ancestry(self):
        original = self.owner_role_fixture
        def role_fixture():
            role = original()
            with role.open("a") as stream:
                stream.write("\ndef resolve(*a, **kw): raise Refused('source is not main')\n")
            return role
        self.owner_role_fixture = role_fixture
        extra = "\ndef c0test_reset_reconcile(*args): raise AssertionError('untrusted source reached reconcile')\n"
        run = self.actual_owner_main("platform-reviewed-apply", ["c0test-reset-reconcile", SHA, "b"*64], extra=extra)
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(self.rows(), [])

    def test_reset_preview_state_pull_only_and_read_modes_no_raw_borrow(self):
        run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    env = {"PLATFORM_TOFU_JOB":"reviewed-apply", "PLATFORM_TOFU_PROFILE":"c0test-exact-proof"}
    context._policy(["tofu", "tofu/customers", "state", "pull"], env)
    for command in (["state", "push", "evil"], ["state", "rm", "module.gateway"],
                    ["apply", "reviewed.tfplan"]):
        try: context._policy(["tofu", "tofu/customers", *command], env)
        except ValueError: pass
        else: raise AssertionError("preview admitted mutation")
''', args=["c0test-reset-plan", SHA])
        self.assertEqual(run.returncode, 0, run.stderr)
        for mode, operation in (("c0test-reset-reconcile", "observe"), ("c0test-reset-view", "view-init")):
            run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    env = {"PLATFORM_TOFU_JOB":"reviewed-apply", "PLATFORM_TOFU_PROFILE":"c0test-exact-proof"}
    context._policy(["c0test-reset-internal", sys.argv[1].endswith("view") and "view-init" or "observe", SHA, "b"*64], env)
    for args in (["tofu", "tofu/customers", "apply", "reviewed.tfplan"],
                 ["c0test-reset-internal", "host-apply", SHA, "b"*64]):
        try: context._policy(args, env)
        except ValueError: pass
        else: raise AssertionError("read-only owner admitted effect")
''', args=[mode, SHA, "b"*64])
            self.assertEqual(run.returncode, 0, run.stderr)

    def test_openbao_actual_main_drill_saved_plan_job_shell_and_state(self):
        for mode in ("drill-host-up", "drill-host-down"):
            with self.subTest(mode=mode):
                self.events.unlink(missing_ok=True)
                run = self.actual_owner_main("platform-openbao", [mode, SHA])
                self.assertEqual(run.returncode, 0, run.stderr)
                rows = self.rows()
                self.assertEqual([r["argv"][0] for r in rows], ["init", "workspace", "workspace", "plan", "show", "apply"])
                self.assertTrue(all(r["workspace"] == "drill" for r in rows[3:]))
                self.assertTrue((self.locks / "prod-forge-openbao@drill.lock").exists())
                self.assertFalse((self.locks / "prod-forge-openbao.lock").exists())

    def keycloak_script_fixture(self):
        root = FILES.parents[3]
        script = (root / "scripts/keycloak/gateway-deploy.sh").read_text()
        put(self.tree / "scripts/keycloak/gateway-deploy.sh",
            script.replace("/usr/local/libexec/platform-runner/platform-job-context", str(self.helper)))
        # Substitute only the credential/API helper boundary; the actual step
        # functions, shell pipelines/subshells and provider calls are unchanged.
        put(self.tree / "scripts/openbao/lib.sh", '''set -euo pipefail
umask 077
REPO="$(cd "$(dirname "DOLLAR{BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO"
need_root() { :; }
need_tools() { for t in "$@"; do command -v "$t" >/dev/null; done; }
say() { printf '%s\\n' "$*"; }
die() { printf '%s\\n' "$*" >&2; exit 1; }
bao_any_addr() { echo https://fixture.invalid; }
bao_state() { echo unsealed; }
gateway_login() { echo fixture-session; }
'''.replace('DOLLAR', '$'))
        lib = self.tree / "scripts/openbao/lib.sh"
        lib.write_text(lib.read_text() + "\nexport KEYCLOAK_RUN_DIR=" + str(self.base) + "\n")
        put(self.base / "bin/bao", '#!/bin/sh\nif [ "$1 $2" = "kv get" ]; then\n for last; do :; done\n case "$last" in */admin-client|*/r2-backup) exit 0;; *) exit 1;; esac\nfi\ncat >/dev/null\n')
        self.refresh_installed_fixture_source()

    def test_keycloak_failover_waits_for_the_guardian_before_exec(self):
        self.keycloak_script_fixture()
        self.owner = self.shelf / "sbin/platform-keycloak"
        (self.tree / "ansible").mkdir()
        self.refresh_installed_fixture_source()
        playbook = self.base / "playbook-ran"
        put(self.base / "bin/ansible-playbook", f'#!/bin/sh\nprintf "%s\\n" "$@" > {playbook}\n')
        run = self.run_owner(f'''
real_popen = job.subprocess.Popen
def delay_guardian(command, **kwargs):
    if command[3:4] == ["guard"]:
        time.sleep(0.5)
        assert not Path({str(playbook)!r}).exists(), "Ansible ran before the guardian was ready"
    return real_popen(command, **kwargs)
job.subprocess.Popen = delay_guardian
with job.start(__file__, SHA, TREE, authority="installed") as context:
    sys.exit(context.run_keycloak("postgres-verify", env={{"PATH": {str(self.base / 'bin') + ':/usr/bin:/bin'!r}}}).returncode)
''', args=["postgres-verify", SHA])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(playbook.read_text().splitlines(), ["playbooks/keycloak-postgres-verify.yml"])

    def test_keycloak_actual_main_registered_script_output_pipelines(self):
        self.keycloak_script_fixture()
        run = self.actual_owner_main("platform-keycloak", ["console-handoff", SHA])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual([r["argv"][0] for r in self.rows()], ["init", "output", "init", "output"])
        self.assertNotIn("fixture-secret", run.stdout + run.stderr)

    def test_keycloak_actual_main_registered_script_raw_profile(self):
        self.keycloak_script_fixture()
        run = self.actual_owner_main("platform-keycloak", ["keys", SHA])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual([r["argv"][0] for r in self.rows()], ["init", "output"], run.stderr)
        self.assertNotIn("fixture-secret", run.stdout + run.stderr)

    def keycloak_management_check_fixture(self):
        self.keycloak_script_fixture()
        source = (FILES.parents[3] / "scripts/keycloak/gateway-deploy.sh").read_text()
        start = source.index("check_management() {")
        end = source.index("\n}\n", start) + 2
        helper = source[start:end]
        self.assertIn('  management_access\n', helper)
        # Keep the actual common function and both provider argv unchanged.
        # Only its external credential/API boundary is replaced. No migration,
        # delivery or bootstrap-disable effect is performed by this proof.
        helper = helper.replace('  management_access\n', '  : # credential/API boundary\n')
        script = '\n'.join(['#!/usr/bin/bash', 'set -euo pipefail',
                            'say() { :; }', helper, 'check_management', ''])
        put(self.tree / "scripts/keycloak/gateway-deploy.sh", script)
        put(self.base / "bin/tofu", '#!/usr/bin/python3\nimport json,sys\n'
            + 'with open(' + repr(str(self.events)) + ',"a") as f:'
            + 'f.write(json.dumps(dict(argv=sys.argv[1:]))+chr(10))\n')
        self.refresh_installed_fixture_source()

    def test_keycloak_composite_management_validation_actual_outer_owners(self):
        self.keycloak_management_check_fixture()
        for step in ("check-management", "migrate-management", "retire-bootstrap"):
            with self.subTest(step=step):
                self.events.unlink(missing_ok=True)
                run = self.actual_owner_main("platform-keycloak", [step, SHA])
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual([r["argv"] for r in self.rows()], [
                    ["init", "-input=false", "-lockfile=readonly"],
                    ["plan", "-input=false"]])

    def test_keycloak_composite_checks_keep_exact_state_argv_and_script(self):
        self.keycloak_management_check_fixture()
        self.owner = self.shelf / "sbin/platform-keycloak"
        script = self.tree / "scripts/keycloak/gateway-deploy.sh"
        for step in ("check-management", "migrate-management", "retire-bootstrap"):
            for bad in ('tofu tofu/console plan -input=false',
                        'tofu tofu/keycloak plan -input=false -destroy',
                        'tofu tofu/keycloak init -input=false -lockfile=readonly -upgrade',
                        'tofu tofu/keycloak state list'):
                with self.subTest(step=step, bad=bad):
                    put(script, '#!/usr/bin/bash\nset -e\n"$PLATFORM_TOFU" ' + bad + '\n')
                    self.refresh_installed_fixture_source()
                    run = self.actual_owner_main("platform-keycloak", [step, SHA])
                    self.assertNotEqual(run.returncode, 0, run.stderr)
                    self.assertIn("no live installed parent", run.stderr)
                    self.assertEqual(self.rows(), [])
            # A bash -c grandchild is not the exact registered installed script.
            put(script, '#!/usr/bin/bash\n/bin/bash -c '
                + "'\"$PLATFORM_TOFU\" tofu tofu/keycloak plan -input=false; rc=$?; exit \"$rc\"'\n")
            self.refresh_installed_fixture_source()
            run = self.actual_owner_main("platform-keycloak", [step, SHA])
            self.assertNotEqual(run.returncode, 0, run.stderr)
            self.assertEqual(self.rows(), [])
        # The same fixed function cannot be borrowed by an unrelated step.
        self.keycloak_management_check_fixture()
        run = self.actual_owner_main("platform-keycloak", ["staff-status", SHA])
        self.assertNotEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.rows(), [])

    def test_keycloak_script_cannot_change_state_argv_or_delegate_arbitrary_script(self):
        self.owner = self.shelf / "sbin/platform-keycloak"
        script = self.tree / "scripts/keycloak/gateway-deploy.sh"
        for bad in ('output tofu/console', 'tofu tofu/keycloak state list', 'apply tofu/keycloak ' + SHA):
            with self.subTest(bad=bad):
                put(script, '#!/bin/bash\n"$PLATFORM_TOFU" ' + bad + '\n')
                self.refresh_installed_fixture_source()
                run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    r = context.run_keycloak("console-handoff", env={"PATH":"/usr/bin:/bin", "PLATFORM_TOFU":TOFU})
    assert r.returncode != 0
''', args=["console-handoff", SHA])
                self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.rows(), [])
        # Keep -c alive after the provider; bash may otherwise exec-replace
        # itself, leaving an exact direct provider child, not a shell link.
        put(script, '#!/bin/bash\n/bin/bash -c \'"$PLATFORM_TOFU" output tofu/keycloak; rc=$?; exit "$rc"\'\n')
        self.refresh_installed_fixture_source()
        run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    r = context.run_keycloak("console-handoff", env={"PATH":"/usr/bin:/bin", "PLATFORM_TOFU":TOFU})
    assert r.returncode != 0
''', args=["console-handoff", SHA])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.rows(), [])
        run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    try:
        context.run(["/usr/bin/bash", "/tmp/arbitrary", "console-handoff"], cwd=TREE, _keycloak=True)
    except ValueError: pass
    else: raise AssertionError("arbitrary script admitted")
''', args=["console-handoff", SHA])
        self.assertEqual(run.returncode, 0, run.stderr)

    def refresh_installed_fixture_source(self):
        # Fixture installation boundary only; this is not activate() or a live install.
        for path in [self.store, *self.store.rglob("*")]:
            if not path.is_symlink(): path.chmod(0o700 if path.is_dir() else 0o600)
        shutil.rmtree(self.store)
        shutil.copytree(self.tree, self.store)
        (self.store / ".platform-approved-source").unlink(missing_ok=True)
        for path in sorted(self.store.rglob("*"), reverse=True):
            path.chmod(0o500 if path.is_dir() or path.stat().st_mode & 0o111 else 0o400)
        self.store.chmod(0o500)
        loader = importlib.machinery.SourceFileLoader("refresh_source", str(self.lib / "platform-approved-source"))
        approved = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(approved)
        Path(str(self.store) + ".json").write_text(json.dumps({"source":SHA,"verified_install":True,
                                                              "tree":approved.manifest(str(self.store), immutable=True)}))

    def test_keycloak_installed_main_nested_apply_keeps_source_verifier_and_prompt(self):
        self.keycloak_script_fixture()
        # Credential/API boundary supplies already held durable credentials;
        # it does not grant a source installation or provider admission.
        put(self.base / "bin/bao", '#!/bin/sh\nif [ "$1 $2" = "kv get" ]; then echo fixture-secret; fi\n')
        self.refresh_installed_fixture_source()
        for answer in ("no", "yes"):
            with self.subTest(answer=answer):
                self.events.unlink(missing_ok=True)
                # Ordinary hardware-key sudo is the native admission seam;
                # use the REAL runtime classifier and installed source chain.
                run = self.actual_owner_main("platform-keycloak", ["realm", SHA], input=answer + "\n")
                rows = self.rows()
                self.assertEqual([r["argv"][0] for r in rows], ["init", "plan"] + (["apply"] if answer == "yes" else []), run.stderr)
                self.assertEqual(run.returncode == 0, answer == "yes", run.stderr)
                self.assertNotIn("fixture-secret", run.stdout + run.stderr)

    def test_keycloak_installed_read_main_needs_no_new_source_touch(self):
        self.keycloak_script_fixture()
        put(self.base / "bin/bao", '#!/bin/sh\nif [ "$1 $2" = "kv get" ]; then echo fixture-secret; fi\n')
        put(self.base / "bin/curl", '#!/bin/sh\nprintf \'{"access_token":"fixture-token"}\\n\'\n')
        self.refresh_installed_fixture_source()
        extra = '''
original_load = load_role_self
def load_role_self():
    rs = original_load()
    def no_touch(*a): raise AssertionError("installed read requested a source installation touch")
    rs.require_owner_go = no_touch
    return rs
'''
        run = self.actual_owner_main("platform-keycloak", ["staff-status", SHA], extra=extra)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual([r["argv"][0] for r in self.rows()], ["init", "output"])
        self.assertEqual(json.loads(run.stdout), [])
        self.assertNotIn("fixture-secret", run.stdout + run.stderr)

    def test_actual_roboforge_permission_owner_direct_and_nested_need_native_key(self):
        role = self.owner_role_fixture()
        original = (FILES / "platform-role-self").read_text()
        function = next(n for n in ast.parse(original).body if isinstance(n, ast.FunctionDef) and n.name == "require_owner_go")
        # Use the actual installed owner's claim implementation with no window.
        with role.open("a") as stream: stream.write("\n" + ast.get_source_segment(original, function) + "\n")
        claim = (FILES / "platform-go-claim").read_text().replace('FORCED_COMMAND = "/usr/local/libexec/platform-runner/platform-operator-command"', 'FORCED_COMMAND = ' + repr(str(self.lib / "platform-operator-command")))
        claim = claim.replace('if os.geteuid() != 0:', 'if os.geteuid() != ' + str(os.getuid()) + ':')
        claim = claim.replace('WINDOW_DIR = "/run/platform-key-window"', 'WINDOW_DIR = ' + repr(str(self.base / "missing-key-window")))
        put(self.shelf / "sbin/platform-go-claim", claim)
        # A direct actual helper invocation cannot synthesize a turn from root,
        # nesting, SUDO_USER or an installed code snapshot.
        owner = self.shelf / "sbin/platform-customer-gateway"
        put(owner, self.prelude + 'loader=importlib.machinery.SourceFileLoader("infra_role", '+repr(str(role))+f')\nrs=importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name,loader))\nloader.exec_module(rs)\nrs.require_owner_go("platform-customer-gateway", ["roboforge-install", "{TEAM_BOX}", SHA])\n')
        for nested in (False, True):
            cmd = [sys.executable, "-I", str(owner), "roboforge-install", TEAM_BOX, SHA]
            if nested: cmd = [sys.executable, "-I", "-c", "import subprocess,sys;sys.exit(subprocess.run(sys.argv[1:]).returncode)", *cmd]
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("required YubiKey sitting did not grant", result.stderr)
            self.assertEqual(self.rows(), [])

    def test_actual_classifier_preserves_noncertificate_native_operations(self):
        loader = importlib.machinery.SourceFileLoader("real_claims", str(FILES / "platform-go-claim"))
        claims = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(claims)
        claims.FORCED_COMMAND = str(FILES / "platform-operator-command")
        self.assertEqual(claims.owner_wire("platform-keycloak", ["console-handoff", SHA]),
                         "1212 keycloak-console-handoff " + SHA)
        self.assertFalse(claims.operation_requires_go("platform-keycloak", ["staff-status", SHA]))
        self.assertTrue(claims.operation_requires_go("platform-keycloak", ["console-handoff", SHA]))
        for name, args in (("platform-workstation", ["apply", "ws-1", SHA]),
                           ("platform-testbox", ["plan", SHA]),
                           ("platform-octopool", ["migrate", SHA]),
                           ("platform-openbao", ["drill-host-up", SHA]),
                           ("platform-keycloak", ["realm", SHA])):
            with self.subTest(owner=name):
                self.assertIsNone(claims.owner_wire(name, args))
                self.assertFalse(claims.operation_requires_go(name, args))

    def test_roboforge_agent_inventory_stays_outside_bound_source_before_output(self):
        import base64
        host = f"prod-gw-{TEAM_BOX}-01"
        binding = dict(host=host, server_id="12345678-1234-1234-1234-123456789abc")
        key = "ssh-ed25519 " + base64.b64encode(b"\0\0\0\x0bssh-ed25519\0\0\0\x20" + b"\xa9" * 32).decode()
        put(self.tree / f"hosts/{host}/operator-enrollment.json", json.dumps(dict(server_id=binding["server_id"], gateway_host_key=key)))
        (self.tree / "ansible").mkdir()
        receipt = self.base / "inventory-receipt"
        put(self.base / "bin/ansible-playbook", f'''#!/usr/bin/python3
import json,os,sys
from pathlib import Path
inventory=Path(sys.argv[sys.argv.index("-i")+1])
assert inventory.stat().st_mode & 0o777 == 0o600
assert not inventory.is_relative_to({str(self.tree)!r})
Path({str(receipt)!r}).write_text(str(inventory))
assert os.environ["TUNNEL_SERVICE_TOKEN_SECRET"] == "fixture-secret"
assert json.loads(inventory.read_text())["all"]["hosts"][{host!r}]["roboforge_server_id"] == {binding["server_id"]!r}
''')
        extra = f'''
loader = importlib.machinery.SourceFileLoader("real_context", {str(self.helper)!r})
context_module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(context_module)
with context_module.start(__file__, {SHA!r}, {str(self.tree)!r}, authority="installed") as context:
    _PROVIDER_JOBS[{str(self.tree)!r}] = context
    for withdraw in (False, True):
        assert run_roboforge_agent({str(self.tree)!r}, {{"PATH":{str(self.base / "bin") + ":/usr/bin:/bin"!r}}}, {binding!r}, withdraw=withdraw) == 0
        context._verify_source()
    _PROVIDER_JOBS.clear()
assert not os.path.exists(open({str(receipt)!r}).read())
sys.exit(0)
'''
        self.refresh_installed_fixture_source()
        run = self.actual_owner_main("platform-customer-gateway", ["roboforge-install", TEAM_BOX, SHA], extra=extra)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual([r["argv"][0] for r in self.rows()], ["init", "output", "init", "output"])
        self.assertNotIn("fixture-secret", run.stdout + run.stderr)

    def test_warp_profile_actual_main_uses_registered_selected_saved_plan(self):
        loader = importlib.machinery.SourceFileLoader("profile_fixtures", str(FILES.parent / "tests/test-platform-warp-profile.py"))
        fixture = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader)); loader.exec_module(fixture)
        sequence = [fixture.plan(fixture.profile(), fixture.deferred()), fixture.plan(fixture.profile()),
                    fixture.plan(fixture.profile()),
                    fixture.plan(fixture.profile(True)), fixture.plan(fixture.profile(True), fixture.deferred())]
        plans = self.base / "profile-plans.json"; plans.write_text(json.dumps(sequence))
        provider = self.base / "bin/tofu"; code = provider.read_text()
        code = code.replace("if sys.argv[1:2] == [\"show\"]: print('{\"resource_changes\":[]}')", f'''if sys.argv[1:2] == ["show"]:
    path=Path({str(plans)!r}); plans=json.loads(path.read_text()); print(json.dumps(plans.pop(0))); path.write_text(json.dumps(plans))''')
        put(provider, code)
        for name in ("platform-tofu-sandbox", "platform-reviewed-plan"):
            put(self.lib / name if name.endswith("sandbox") else self.shelf / "sbin" / name, "# installed fixture\n")
        extra = f'''
import shutil
from pathlib import Path
for name, installed in (("platform-reviewed-apply", __file__), ("platform-tofu", TOFU),
                        ("platform-tofu-sandbox", TOOLS + "/libexec/platform-runner/platform-tofu-sandbox"),
                        ("platform-reviewed-plan", TOOLS + "/sbin/platform-reviewed-plan")):
    path = Path({str(self.tree)!r}, "ansible/roles/gateway-runner/files", name)
    path.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(installed, path)
'''
        self.owner_role_fixture()
        self.owner = self.shelf / "sbin/platform-reviewed-apply"
        source = (FILES / "platform-reviewed-apply").read_text()
        source = source[:source.rindex('if __name__ == "__main__":')]
        source = source.replace('if os.geteuid() != 0:', f'if os.geteuid() != {os.getuid()}:')
        source = source.replace('TOOLS = tools_root(__file__)', f'TOOLS = {str(self.shelf)!r}')
        source = source.replace('st.st_uid != 0', f'st.st_uid != {os.getuid()}')
        source = source.replace('info.st_uid != 0', f'info.st_uid != {os.getuid()}')
        source = source.replace('dir="/run"', f'dir={str(self.base)!r}')
        source = source.replace('"/usr/bin/systemctl"', repr(str(self.base / "bin/systemctl")))
        # actual_owner_main constructs these identical installed owner bytes.
        ending = f"\nWORK = {str(self.base / 'platform-reviewed-apply-work')!r}\nSOURCE_WORK = {str(self.base / 'source-jobs')!r}\nROLE_SELF = {str(self.shelf / 'sbin/platform-role-self')!r}\nAPPLIED_DIR = {str(self.base / 'applied')!r}\n"
        put(self.owner, source + ending + extra + '\nsys.exit(main(sys.argv[1:]))\n')
        for name, installed in (("platform-reviewed-apply", self.owner), ("platform-tofu", self.tofu),
                                ("platform-tofu-sandbox", self.lib / "platform-tofu-sandbox"),
                                ("platform-reviewed-plan", self.shelf / "sbin/platform-reviewed-plan")):
            put(self.tree / "ansible/roles/gateway-runner/files" / name, installed.read_text())
        self.refresh_installed_fixture_source()
        run = self.actual_owner_main("platform-reviewed-apply", ["warp-profile", SHA], extra=extra)
        self.assertEqual(run.returncode, 0, run.stderr)
        rows = self.rows()
        self.assertEqual([r["argv"][0] for r in rows], ["init", "plan", "show", "plan", "show", "show", "apply", "plan", "show", "plan", "show"])
        self.assertIn("-target=" + fixture.ra.PROFILE, rows[3]["argv"])
        self.assertEqual(rows[6]["argv"], ["apply", "-input=false", "-no-color", "reviewed.tfplan"])
        self.assertEqual(json.loads(plans.read_text()), [])

    def test_environment_actual_main_registered_plan_apply_and_reconcile(self):
        # Reuse the existing external provider/uid fixture, NOT its dispatch or
        # source/admission harness. Actual main -> Job.run -> complete installed
        # shell -> source verifier, guard, custody records and provider run here.
        loader = importlib.machinery.SourceFileLoader("environment_fixture", str(FILES.parent / "tests/test-leak-guard-environment-route.py"))
        fixture = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader)); loader.exec_module(fixture)
        life = fixture.Lifecycle(); life.setUp(); self.addCleanup(life.doCleanups)
        shell = self.tofu.read_text().replace("LEAK_GUARD_SAVED_DIR=/var/lib/platform-tofu-leak-guard", "LEAK_GUARD_SAVED_DIR=" + str(life.base / "saved"))
        shell = shell.replace('python3 -I - "$@" "$SELF" "$state_hash"', 'python3 -I "' + str(life.base / "record-driver.py") + '" "$@" "$SELF" "$state_hash"')
        shell = shell.replace('r"/opt/platform-tools/releases/[0-9a-f]{40}"', repr(re.escape(str(self.shelf))))
        shell = function(shell, "leak_guard_preflight", 'leak_guard_preflight() {\n  : # external actual-App API fixture only\n}')
        put(self.tofu, shell)
        source = self.tree / "ansible/roles/gateway-runner/files/platform-tofu"; put(source, shell)
        code = (life.base / "provider.py").read_text().replace("(base/'floor')", "Path(" + repr(str(self.base / "applied/github")) + ")")
        put(life.base / "provider.py", code)
        put(self.base / "bin/tofu", f'''#!/usr/bin/python3
import json,os,runpy,sys
with open({str(self.events)!r}, "a") as stream:
    stream.write(json.dumps(dict(argv=sys.argv[1:], cwd=os.getcwd(), workspace=os.environ.get("TF_WORKSPACE"))) + "\\n")
sys.argv = [{str(life.base / "provider.py")!r}, {str(life.base)!r}, *sys.argv[1:]]
runpy.run_path(sys.argv[0], run_name="__main__")
''')
        put(self.lib / 'platform-github-token', '#!/usr/bin/python3\nimport sys\ndef installation_token(p): return \'fixture\'\ndef github(*a): return {}\nif __name__ == \'__main__\': print(\'ghs_\' + \'A\' * 40)\n')
        self.refresh_installed_fixture_source()
        plan = self.actual_owner_main("platform-reviewed-apply", ["leak-guard-environment-plan", SHA])
        self.assertEqual(plan.returncode, 0, plan.stderr)
        ident = json.loads(plan.stdout)["plan_id"]
        apply = self.actual_owner_main("platform-reviewed-apply", ["leak-guard-environment-apply", SHA, ident])
        self.assertEqual(apply.returncode, 0, apply.stderr)
        self.assertEqual((life.base / "saved" / ident / "status").read_text(), "applied\n")
        before = self.rows()
        reconciliation = self.actual_owner_main("platform-reviewed-apply", ["leak-guard-environment-reconcile", SHA, ident])
        self.assertEqual(reconciliation.returncode, 0, reconciliation.stderr)
        self.assertEqual(json.loads(reconciliation.stdout)["result"], "verified-read-only")
        self.assertEqual(sum(r["argv"][0] == "apply" for r in self.rows()), 1)
        self.assertFalse(any(r["argv"][0] == "apply" for r in self.rows()[len(before):]))
        replay = self.actual_owner_main("platform-reviewed-apply", ["leak-guard-environment-apply", SHA, ident])
        self.assertNotEqual(replay.returncode, 0)
        self.assertEqual(sum(r["argv"][0] == "apply" for r in self.rows()), 1)
        self.assertNotIn("never-print", plan.stdout + apply.stdout + reconciliation.stdout + replay.stdout)
        if not getattr(self, "composed_claims", False):
            touches = [json.loads(line)[1][0] for line in (self.base / "source-touches").read_text().splitlines()]
            self.assertEqual(touches, ["leak-guard-environment-apply", "leak-guard-environment-apply"])
        # No-stop reads cannot install candidate code or borrow an apply grant.
        Path(str(self.store) + ".json").unlink()
        before_missing = len(self.rows())
        missing = self.actual_owner_main("platform-reviewed-apply", ["leak-guard-environment-plan", SHA])
        self.assertNotEqual(missing.returncode, 0)
        self.assertEqual(len(self.rows()), before_missing)


    def test_environment_owner_cannot_switch_mode_plan_id_or_raw_profile(self):
        run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    for wrong in (["leak-guard-environment-apply", SHA, "c"*64],
                  ["leak-guard-environment-reconcile", SHA, "b"*64],
                  ["tofu", "tofu/github", "init", "-input=false", "-lockfile=readonly", "-no-color"],
                  ["output", "tofu/github"]):
        try: context.run([TOFU, *wrong], cwd=TREE, env={"PATH":"/usr/bin:/bin", "PLATFORM_TOFU_JOB":"reviewed-apply"})
        except ValueError: pass
        else: raise AssertionError("environment owner borrowed another mode or plan ID")
''', args=["leak-guard-environment-apply", SHA, "b"*64])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.rows(), [])

    def test_reset_internal_child_uses_live_peer_exact_wire_and_source(self):
        # Replace only retained effect/custody here; R7's real wrapper is covered
        # by test-c0test-reset-integration. Keep the real socket and shell check.
        text = self.tofu.read_text()
        text = function(text, "c0test_reset_internal", 'c0test_reset_internal() {\n job_check\n tofu reset-fixture "$@"\n}')
        put(self.tofu, text)
        run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    env = {"PLATFORM_TOFU_JOB":"reviewed-apply", "PLATFORM_TOFU_PROFILE":"c0test-exact-proof", "PATH":"/usr/bin:/bin"}
    args = ["c0test-reset-internal", "verify", SHA, "b"*64]
    r = context.run([TOFU, *args], cwd=TREE, env=env, capture_output=True)
    assert r.returncode == 0, r.stderr
    for wrong in (["c0test-reset-internal", "create", SHA, ""],
                  ["c0test-reset-internal", "human-show", SHA, "b"*64],
                  ["c0test-reset-internal", "verify", SHA, "c"*64],
                  ["c0test-reset-internal", "verify", "c"*40, "b"*64]):
        try: context.run([TOFU, *wrong], cwd=TREE, env=env, capture_output=True)
        except ValueError: pass
        else: raise AssertionError("reset operation/source/ID substituted")
    # Copied env does not register another process with the live parent.
    forged = dict(env, PLATFORM_JOB_CONTEXT=context.path)
    r = subprocess.run([TOFU, *args], cwd=TREE, env=forged, capture_output=True)
    assert r.returncode != 0
    Path(TREE, "tofu/customers/main.tf").write_text("changed")
    try: context.run([TOFU, *args], cwd=TREE, env=env, capture_output=True)
    except ValueError: pass
    else: raise AssertionError("changed reset source admitted")
''', args=["c0test-reset", SHA, "b"*64])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.rows()[0]["argv"][:2], ["reset-fixture", "verify"])

    def test_reset_scratch_is_fixed_private_data_not_source_or_generic_exemption(self):
        run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    slots = Path(TREE, ".c0test-reset-custody")
    slots.mkdir(mode=0o700)
    leaf = slots / "host.json"
    leaf.write_bytes(b"synthetic retained JSON"); leaf.chmod(0o600)
    context._verify_source()
    for kind in ("extra", "link", "hardlink", "mode", "oversize", "directory-mode"):
        if kind == "extra": bad = slots / "plugin.py"; bad.write_text("not source")
        elif kind == "link": bad = slots / "state.json"; bad.symlink_to(leaf)
        elif kind == "hardlink": bad = slots / "state.json"; os.link(leaf, bad)
        elif kind == "mode": bad = None; leaf.chmod(0o644)
        elif kind == "oversize":
            bad = slots / "context.json"
            with bad.open("wb") as stream: stream.truncate((64 << 10) + 1)
            bad.chmod(0o600)
        else: bad = None; slots.chmod(0o755)
        try: context._verify_source()
        except ValueError: pass
        else: raise AssertionError("unsafe reset scratch admitted: " + kind)
        if bad is not None: bad.unlink()
        else: leaf.chmod(0o600); slots.chmod(0o700)
    context._verify_source()
    Path(TREE, "tofu/customers/extra.tf").write_text("not scratch")
    try: context._verify_source()
    except ValueError: pass
    else: raise AssertionError("source addition hidden by reset scratch")
''', args=["c0test-reset", SHA, "b"*64])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.rows(), [])

    def test_non_reset_owner_cannot_use_reset_scratch_exception(self):
        run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    slots = Path(TREE, ".c0test-reset-custody"); slots.mkdir(mode=0o700)
    try: context._verify_source()
    except ValueError: pass
    else: raise AssertionError("ordinary owner borrowed reset data exemption")
''')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.rows(), [])

    def test_positive_reviewed_init_plan_show_saved_apply_and_output(self):
        run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    env = {"PLATFORM_TOFU_JOB": "reviewed-apply", "PATH": "/usr/bin:/bin"}
    for args in (["init", "-input=false", "-lockfile=readonly", "-no-color"],
                 ["plan", "-input=false", "-no-color", "-out=reviewed.tfplan"],
                 ["show", "-json", "reviewed.tfplan"],
                 ["apply", "-input=false", "-no-color", "reviewed.tfplan"]):
        r = context.run([TOFU, "tofu", "tofu/console", *args], cwd=TREE, env=env, capture_output=True)
        if r.returncode: raise RuntimeError(r.stderr)
    for mode, extra in (("output", ["tofu/console"]),):
        r = context.run([TOFU, mode, *extra], cwd=TREE, env=env, capture_output=True)
        if r.returncode: raise RuntimeError(r.stderr)
''')
        self.assertEqual(run.returncode, 0, run.stderr)
        rows = self.rows()
        self.assertEqual([row["argv"][0] for row in rows],
                         ["init", "plan", "show", "apply", "init", "output"])
        self.assertTrue((self.locks / "console.lock").exists())
        self.assertTrue((self.locks / "gateway-role.lock").exists())

    def test_box_workspace_and_parent_state_lock_fd_preserved(self):
        lock = self.locks / f"customers@box-{TEAM_BOX}.lock"
        wrong = self.locks / "customers@box-b12345.lock"
        run = self.run_owner(f'''
import fcntl
with job.start(__file__, SHA, TREE, authority="installed") as context:
    with open({str(lock)!r}, "w") as state:
        fcntl.flock(state, fcntl.LOCK_EX)
        env = {{"PLATFORM_TOFU_JOB": "reviewed-apply", "PLATFORM_TOFU_STATE_LOCK": str(state.fileno())}}
        for args in (["init", "-input=false", "-lockfile=readonly", "-no-color"],
                     ["plan", "-input=false", "-no-color", "-out=reviewed.tfplan"]):
            r = context.run([TOFU, "tofu", "tofu/customers@box-{TEAM_BOX}", *args], cwd=TREE,
                            env=env, pass_fds=(state.fileno(),), capture_output=True)
            assert r.returncode == 0, r.stderr
    with open({str(wrong)!r}, "w") as state:
        fcntl.flock(state, fcntl.LOCK_EX)
        env = {{"PLATFORM_TOFU_JOB": "reviewed-apply", "PLATFORM_TOFU_STATE_LOCK": str(state.fileno())}}
        r = context.run([TOFU, "tofu", "tofu/customers@box-{TEAM_BOX}", "init", "-input=false", "-lockfile=readonly", "-no-color"],
                        cwd=TREE, env=env, pass_fds=(state.fileno(),), capture_output=True)
        assert r.returncode != 0
''', args=[f"tofu/customers@box-{TEAM_BOX}", SHA, "0", "1"])
        self.assertEqual(run.returncode, 0, run.stderr)
        rows = self.rows()
        self.assertEqual([r["argv"][0] for r in rows], ["init", "plan"])
        self.assertEqual(rows[0]["workspace"], None)
        self.assertEqual(rows[1]["workspace"], f"box-{TEAM_BOX}")

    def test_order_and_customer_installed_parents(self):
        for name, directory in (("platform-order-runner", self.lib), ("platform-customer-gateway", self.shelf / "sbin")):
            self.owner = directory / name
            run = self.run_owner(f'''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    r = context.run([TOFU, "output", "tofu/customers@box-{TEAM_BOX}"], cwd=TREE, capture_output=True)
    assert r.returncode == 0, r.stderr
''', args=["apply", TEAM_BOX, SHA] if name == "platform-customer-gateway" else ["run"])
            self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual([r["workspace"] for r in self.rows()], [None, f"box-{TEAM_BOX}", None, f"box-{TEAM_BOX}"])

    def test_order_saved_plan_flow_and_grafana_target_guard(self):
        self.owner = self.lib / "platform-order-runner"
        plan = str(self.base / "order" / "fixture.tfplan")
        run = self.run_owner(f'''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    env = {{"PLATFORM_TOFU_JOB": "order-runner"}}
    for args in (["init", "-input=false", "-lockfile=readonly"],
                 ["plan", "-input=false", "-out=" + {plan!r}],
                 ["show", "-json", {plan!r}],
                 ["apply", "-input=false", {plan!r}]):
        r = context.run([TOFU, "tofu", "tofu/customers@box-{TEAM_BOX}", *args], cwd=TREE, env=env, capture_output=True)
        assert r.returncode == 0, r.stderr
    r = context.run([TOFU, "tofu", "tofu/grafana", "plan", "-input=false", "-out=" + {plan!r}],
                    cwd=TREE, env=env, capture_output=True)
    assert r.returncode != 0
''', args=["run"])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual([row["argv"][0] for row in self.rows()], ["init", "plan", "show", "show", "apply"])
        self.assertEqual([row["workspace"] for row in self.rows()], [None, f"box-{TEAM_BOX}", f"box-{TEAM_BOX}", f"box-{TEAM_BOX}", f"box-{TEAM_BOX}"])

    def test_console_composition_real_job_and_child_boundaries(self):
        # Same installed fixture and real /proc/socket/shell boundary as the
        # other job tests. Only archive transport and physical installation
        # custody are substituted. No native authorization is claimed.
        import hashlib
        release_sha = "05729bf1220179d7f5cbc37d402806f482d4619d"
        base_sha = "729428aec294faa35d6bd00f0fc326ce535700d5"
        base_store = self.store.parent / base_sha
        self.store.rename(base_store)
        self.store = base_store
        self.store.chmod(0o700)
        (self.store / "tofu/console").chmod(0o700)
        bundle = self.store / "tofu/console/bundle"
        bundle.mkdir(mode=0o700)
        (bundle / "worker.js").write_bytes(b"old Worker")
        loader = importlib.machinery.SourceFileLoader("fixture_console_approved", str(self.lib / "platform-approved-source"))
        approved = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(approved)
        for path in sorted(self.store.rglob("*"), reverse=True):
            path.chmod(0o500 if path.is_dir() or path.stat().st_mode & 0o111 else 0o400)
        self.store.chmod(0o500)
        Path(str(self.store) + ".json").write_text(json.dumps({"source":base_sha, "verified_install":True,
                                                            "tree":approved.manifest(str(self.store), immutable=True)}))
        put(self.shelf / "installed-tools.json", json.dumps({"source":base_sha}))
        files = {"tofu/console/bundle/worker.js":b"reviewed Worker"}
        digest = hashlib.sha256(json.dumps({k:["file",False,hashlib.sha256(v).hexdigest()] for k,v in files.items()},
                                          sort_keys=True,separators=(",",":")).encode()).hexdigest()
        release_code = (FILES / "platform-console-release-source").read_text()
        release_code = re.sub(r'BUNDLE_HASH = "[0-9a-f]{64}"', 'BUNDLE_HASH = '+repr(digest), release_code)
        put(self.lib / "platform-console-release-source",release_code)
        # The actual adapter composes the private copy from a tar archive.
        archive_path = self.base / "release.tar.gz"
        import io, tarfile
        with tarfile.open(archive_path,"w:gz") as archive:
            for name,data,kind in [("tofu/console",b"","dir"),
                                    ("tofu/console/main.tf",(self.store/"tofu/console/main.tf").read_bytes(),"file"),
                                    ("tofu/console/bundle/worker.js",b"reviewed Worker","file")]:
                item=tarfile.TarInfo("arcforgelabs-platform-"+release_sha+"/"+name)
                item.type=tarfile.DIRTYPE if kind=="dir" else tarfile.REGTYPE
                item.mode=0o755 if kind=="dir" else 0o644
                item.size=len(data) if kind=="file" else 0
                archive.addfile(item,io.BytesIO(data) if kind=="file" else None)
        put(self.lib / "platform-plan-source", f'''
def tarball(*args): return open({str(archive_path)!r},"rb")
''')
        put(self.lib / "platform-github-token", '''
def installation_token(permissions): return "synthetic"
def github(*args): return {}
''')
        role = self.shelf / "sbin/platform-role-self"
        role.write_text(role.read_text()+'''
def installed_source(): return load("console_approved", LIBEXEC+"/platform-approved-source")
def resolve(*args, **kwargs): pass
def ci_gate_passed(*args): pass
''')
        # A sentinel observes the credential boundary; no real secret is read.
        credentials = self.base / "console-credential-boundary"
        shell = self.tofu.read_text()
        shell = function(shell,"load_env",'load_env() {'+chr(10)+'  printf reached >>'+str(credentials)+chr(10)+'}')
        put(self.tofu,shell)
        composed = self.base / "composed"
        self.prelude += f'''
SHA={release_sha!r}
BASE={base_sha!r}
COMPOSED={str(composed)!r}
role = job.load({str(role)!r},"console_role")
release = role.load("console_release",{str(self.lib / "platform-console-release-source")!r})
if not Path(COMPOSED).exists(): release.ConsoleSource(role).checkout(SHA,COMPOSED)
TREE=COMPOSED
'''
        correct=["tofu/console",release_sha,"0","1"]
        # Reject constructor wires before any provider child or credential use.
        for args in (["tofu/console",release_sha,"1","1"],["tofu/customers",release_sha,"0","1"]):
            run=self.run_owner('''
try: job.start(__file__,SHA,TREE,authority="installed")
except ValueError: pass
else: raise RuntimeError("wrong owner wire admitted")
''',args=args)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertFalse(credentials.exists())
        owner=self.owner
        self.owner=self.shelf / "sbin/platform-order-runner"
        run=self.run_owner('''
try: job.start(__file__,SHA,TREE,authority="installed")
except (ValueError,FileNotFoundError):pass
else: raise RuntimeError("other owner admitted release authority")
''',args=[release_sha])
        self.owner=owner
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertFalse(credentials.exists())
        run=self.run_owner('''
marker=Path(TREE,".platform-approved-source")
marker.write_text(SHA+chr(10))
try: job.start(__file__,SHA,TREE,authority="installed")
except (ValueError,FileNotFoundError):pass
else:raise RuntimeError("artifact used as installed code marker")
finally:marker.write_text(BASE+chr(10))
''',args=correct)
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertFalse(credentials.exists())
        run=self.run_owner('''
with job.start(__file__,SHA,TREE,authority="installed") as context:
    assert context.authority["code_sha"]==BASE
    assert context.authority["artifact_sha"]==SHA
    env={"PATH":"/usr/bin:/bin","PLATFORM_TOFU_JOB":"reviewed-apply"}
    for state in ("tofu/customers","tofu/console@box-c0test"):
        try:context.run([TOFU,"tofu",state,"init","-input=false","-lockfile=readonly","-no-color"],cwd=TREE,env=env,capture_output=True)
        except ValueError:pass
        else:raise RuntimeError("wrong child state admitted")
    worker=Path(TREE,"tofu/console/bundle/worker.js")
    data=worker.read_bytes();worker.write_bytes(b"changed after bind")
    try:context.run([TOFU,"tofu","tofu/console","init","-input=false","-lockfile=readonly","-no-color"],cwd=TREE,env=env,capture_output=True)
    except ValueError:pass
    else:raise RuntimeError("post-bind mutation admitted")
    finally:worker.write_bytes(data)
''',args=correct)
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertFalse(credentials.exists())
        # Positive execution traverses constructor, bind, Unix peer admission,
        # real shell and saved-plan custody before the fake provider effect.
        run=self.run_owner('''
with job.start(__file__,SHA,TREE,authority="installed") as context:
    env={"PATH":"/usr/bin:/bin","PLATFORM_TOFU_JOB":"reviewed-apply"}
    for command in (["init","-input=false","-lockfile=readonly","-no-color"],
                    ["plan","-input=false","-no-color","-out=reviewed.tfplan"],
                    ["show","-json","reviewed.tfplan"],
                    ["apply","-input=false","-no-color","reviewed.tfplan"]):
        r=context.run([TOFU,"tofu","tofu/console",*command],cwd=TREE,env=env,capture_output=True)
        assert r.returncode==0,r.stderr
''',args=correct)
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertTrue(credentials.exists())
        self.assertEqual([r["argv"][0] for r in self.rows()],["init","plan","show","apply"])

    def test_installed_source_actual_process_and_private_copy(self):
        dest = self.base / "copy"
        run = self.run_owner(f'''
with job.start(__file__, SHA, authority="installed") as context:
    r = context.run([SOURCE, SHA, {str(dest)!r}], cwd=TREE, capture_output=True)
    if r.returncode: raise RuntimeError(r.stderr)
    context.bind_source({str(dest)!r})
    r = context.run([TOFU, "output", "tofu/console"], cwd={str(dest)!r}, capture_output=True)
    if r.returncode: raise RuntimeError(r.stderr)
''')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertTrue((dest / "tofu/console/main.tf").exists())
        self.assertEqual(dest.stat().st_mode & 0o777, 0o700)

    def test_lock_directory_custody_is_checked_for_a_registered_child(self):
        for kind, expected in (("mode", "must be root:root 0700"), ("symlink", "missing or not a directory")):
            with self.subTest(kind=kind):
                if kind == "mode": self.locks.chmod(0o777)
                else:
                    self.locks.rmdir()
                    self.locks.symlink_to(self.base)
                try:
                    result = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    r=context.run([TOFU,"tofu","tofu/console","init","-input=false","-lockfile=readonly","-no-color"],cwd=TREE,env={"PATH":"/usr/bin:/bin","PLATFORM_TOFU_JOB":"reviewed-apply"},capture_output=True)
    print(r.stderr.decode(),file=sys.stderr)
    if r.returncode == 0: raise RuntimeError("unsafe lock directory admitted")
''')
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn(expected, result.stderr)
                    self.assertEqual(self.rows(), [])
                finally:
                    if kind == "symlink": self.locks.unlink();self.locks.mkdir(mode=0o700)
                    else:self.locks.chmod(0o700)

    def test_running_unit_state_is_checked_for_a_registered_child(self):
        for state in ("console", "console-extra", "other"):
            with self.subTest(state=state):
                self.events.unlink(missing_ok=True)
                put(self.base / "bin/systemctl", '#!/bin/sh\necho "platform-apply-' + state + '-1-2.service loaded active running"\n')
                result=self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    r=context.run([TOFU,"tofu","tofu/console","init","-input=false","-lockfile=readonly","-no-color"],cwd=TREE,env={"PATH":"/usr/bin:/bin","PLATFORM_TOFU_JOB":"reviewed-apply"},capture_output=True)
    print(r.returncode)
    print(r.stderr.decode(),file=sys.stderr)
''')
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertEqual(bool(self.rows()),state != "console",result.stderr)
                if state == "console":self.assertIn("an apply unit for console is still running",result.stderr)
                else:self.assertEqual([row["argv"][0] for row in self.rows()],["init"])

    def test_real_shell_source_verifier_link(self):
        # apply fetches through env -i -> installed source verifier, then runs
        # init/plan/show. Decline the final interactive apply in this fixture.
        run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    r = context.run([TOFU, "apply", "tofu/console", SHA], cwd=TREE,
                    env={"PATH": "/usr/bin:/bin"}, input=b"no\\n", capture_output=True)
    print(r.stderr.decode(), file=sys.stderr)
    if b"no source" in r.stderr or b"parent" in r.stderr: raise RuntimeError(r.stderr)
''')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual([row["argv"][0] for row in self.rows()], ["init", "plan"], run.stderr)

    def test_shell_command_substitution_source_link(self):
        text = self.tofu.read_text()
        text = text.replace('  env -i PATH="$PATH" HOME=/root LANG=C.UTF-8 PLATFORM_JOB_CONTEXT=',
                            '  verifier_output="$(env -i PATH="$PATH" HOME=/root LANG=C.UTF-8 PLATFORM_JOB_CONTEXT=')
        text = text.replace('"${admission[@]}" </dev/null ||',
                            '"${admission[@]}" </dev/null; rc=$?; :; exit "$rc")" ||')
        self.tofu.write_text(text)
        run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    r = context.run([TOFU, "apply", "tofu/console", SHA], cwd=TREE,
                    input=b"no\\n", capture_output=True)
    print(r.stderr.decode(), file=sys.stderr)
''')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual([row["argv"][0] for row in self.rows()], ["init", "plan"], run.stderr)

    def test_copied_environment_does_not_enroll_a_sibling(self):
        run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    env = {job.CHANNEL: context.path, "PLATFORM_TOFU_JOB": "reviewed-apply"}
    r = subprocess.run([TOFU, "output", "tofu/console"], cwd=TREE, env=env, capture_output=True)
    assert r.returncode != 0
''')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.rows(), [])

    def test_source_stack_cwd_and_command_substitution_refused(self):
        run = self.run_owner(f'''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    for argv, cwd in (([SOURCE, "b" * 40, {str(self.base / "wrong")!r}], TREE),
                      ([TOFU, "output", "tofu/console"], {str(self.base)!r})):
        try: context.run(argv, cwd=cwd, capture_output=True)
        except ValueError: pass
        else: raise AssertionError("unbound source/cwd ran")
    env = {{"PLATFORM_TOFU_JOB": "order-runner"}}
    for stack, args in (("tofu/customers", ["init", "-input=false", "-lockfile=readonly"]),
                        ("tofu/console", ["apply", "-auto-approve"]),
                        ("tofu/grafana", ["plan", "-input=false", "-out=/var/lib/platform-order-runner/x.tfplan"])):
        try: r = context.run([TOFU, "tofu", stack, *args], cwd=TREE, env=env, capture_output=True)
        except ValueError: continue
        assert r.returncode != 0, (stack, args)
''')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.rows(), [])

    def test_candidate_authority_and_snapshot_copy_drift(self):
        run = self.run_owner('''
for approval in ("different wire", "reviewed fixture " + "b" * 40, "reviewed fixture " + SHA):
    try: job.start(__file__, SHA, TREE, authority="attended", approval=approval)
    except ValueError: pass
    else: raise AssertionError("wire substitution admitted")
with job.start(__file__, SHA, TREE, authority="installed") as context:
    r = context.run([TOFU, "output", "tofu/console"], cwd=TREE, capture_output=True)
    assert r.returncode == 0, r.stderr
Path(TREE, "injected.tf").write_text("hostile")
try: job.start(__file__, SHA, TREE, authority="installed")
except ValueError: pass
else: raise AssertionError("source drift admitted")
''')
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_missing_activation_never_falls_back_to_attended_source(self):
        Path(str(self.store) + ".json").unlink()
        run = self.run_owner('''
for kind, approval in (("installed", None), ("attended", "reviewed fixture " + SHA)):
    try: job.start(__file__, SHA, TREE, authority=kind, approval=approval)
    except (ValueError, OSError): pass
    else: raise AssertionError("uninstalled source admitted")
''')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.rows(), [])

    def test_pid_start_ticks_and_live_argv_cwd_bound_at_socket(self):
        # Corrupt only the stored expected identity, never proc/socket replies.
        # Actual children must fail for every mismatched part of registration.
        run = self.run_owner('''
for field, value in (("ticks", "0"), ("args", ["output", "tofu/customers"]), ("cwd", "/")):
    with job.start(__file__, SHA, TREE, authority="installed") as context:
        original = context._match
        def changed(entry):
            expected = dict(entry)
            expected[field] = value
            return original(expected)
        context._match = changed
        r = context.run([TOFU, "output", "tofu/console"], cwd=TREE, capture_output=True)
        assert r.returncode != 0
''')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.rows(), [])

    def test_owner_profile_state_and_post_bind_source_drift_refused(self):
        run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    for env, state, command in (({}, "tofu/console", ["destroy", "-auto-approve"]),
                                ({"PLATFORM_TOFU_JOB": "retire-worker"}, "tofu/console", ["init"]),
                                ({"PLATFORM_TOFU_JOB": "reviewed-apply"}, "tofu/customers@box-b12345", ["init"])):
        try: context.run([TOFU, "tofu", state, *command], cwd=TREE, env=env, capture_output=True)
        except ValueError: pass
        else: raise AssertionError("owner authority substitution admitted")
    env = {"PLATFORM_TOFU_JOB": "reviewed-apply"}
    r = context.run([TOFU, "tofu", "tofu/console", "destroy", "-auto-approve"], cwd=TREE, env=env, capture_output=True)
    assert r.returncode != 0
    Path(TREE, "tofu/console/main.tf").write_text("changed after binding")
    try: context.run([TOFU, "output", "tofu/console"], cwd=TREE, capture_output=True)
    except ValueError: pass
    else: raise AssertionError("post-bind source substitution admitted")
''')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.rows(), [])

    def test_saved_plan_must_be_shown_unchanged_and_cannot_replay(self):
        run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    env = {"PLATFORM_TOFU_JOB": "reviewed-apply"}
    def call(*args):
        r = context.run([TOFU, "tofu", "tofu/console", *args], cwd=TREE, env=env, capture_output=True)
        assert r.returncode == 0, r.stderr
    call("plan", "-input=false", "-no-color", "-out=reviewed.tfplan")
    try: call("apply", "-input=false", "-no-color", "reviewed.tfplan")
    except ValueError: pass
    else: raise AssertionError("unshown plan applied")
    call("show", "-json", "reviewed.tfplan")
    plan = Path(TREE, "tofu/console/reviewed.tfplan")
    before = plan.read_bytes()
    plan.write_bytes(b"substitution")
    try: call("apply", "-input=false", "-no-color", "reviewed.tfplan")
    except ValueError: pass
    else: raise AssertionError("substituted shown plan applied")
    plan.write_bytes(before)
    call("apply", "-input=false", "-no-color", "reviewed.tfplan")
    try: call("apply", "-input=false", "-no-color", "reviewed.tfplan")
    except ValueError: pass
    else: raise AssertionError("used plan replayed")
''')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual([row["argv"][0] for row in self.rows()], ["plan", "show", "apply"])

    def test_c0test_health_owner_positive_and_wrong_target_negative(self):
        self.owner = self.shelf / "sbin/platform-customer-gateway"
        run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    r = context.run([TOFU, "c0test-health-inputs"], cwd=TREE, capture_output=True)
    assert r.returncode == 0, r.stderr
    try: context.run([TOFU, "roboforge-binding-input"], cwd=TREE, capture_output=True)
    except ValueError: pass
    else: raise AssertionError("wrong health target admitted")
''', args=["health", "c0test", SHA])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual([row["argv"][0] for row in self.rows()], ["init", "output", "output"])

    def test_unrelated_intermediate_source_shell_is_rejected(self):
        text = self.tofu.read_text().replace('  env -i PATH="$PATH" HOME=/root LANG=C.UTF-8 PLATFORM_JOB_CONTEXT=',
                '  /bin/bash -c \'"$@"; rc=$?; :; exit "$rc"\' bridge env -i PATH="$PATH" HOME=/root LANG=C.UTF-8 PLATFORM_JOB_CONTEXT=')
        self.tofu.write_text(text)
        run = self.run_owner('''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    r = context.run([TOFU, "apply", "tofu/console", SHA], cwd=TREE, input=b"no\\n", capture_output=True)
    assert r.returncode != 0
    assert b"no source" in r.stderr, r.stderr
''')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.rows(), [])

    def test_parent_death_revokes_running_provider_group(self):
        put(self.owner, "#!/usr/bin/python3 -I\n" + self.prelude + '''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    context.run([TOFU, "output", "tofu/console"], cwd=TREE,
                env={"WAIT_PROVIDER": "1"}, capture_output=True)
''')
        owner = subprocess.Popen([sys.executable, "-I", str(self.owner), "tofu/console", SHA, "0", "0"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            deadline = time.monotonic() + 10
            marker = self.base / "provider-pid"
            while not marker.exists() and owner.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(marker.exists(), owner.stderr.read() if owner.poll() is not None else "provider did not start")
            provider = int(marker.read_text())
            owner.kill()
            owner.wait(timeout=5)
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if process_has_exited(provider):
                    break
                time.sleep(0.02)
            else:
                self.fail("provider survived owner death")
        finally:
            if owner.poll() is None:
                owner.kill()
                owner.wait()
            owner.stderr.close()

    def test_shell_exit_also_revokes_surviving_provider(self):
        put(self.owner, "#!/usr/bin/python3 -I\n" + self.prelude + '''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    context.run([TOFU, "output", "tofu/console"], cwd=TREE,
                env={"WAIT_PROVIDER": "1"}, capture_output=True)
''')
        owner = subprocess.Popen([sys.executable, "-I", str(self.owner), "tofu/console", SHA, "0", "0"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        shell = None
        try:
            deadline = time.monotonic() + 10
            marker = self.base / "provider-pid"
            while not marker.exists() and owner.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(marker.exists(), owner.stderr.read() if owner.poll() is not None else "provider did not start")
            provider = int(marker.read_text())
            shell = int(next(row.split()[1] for row in Path(f"/proc/{provider}/status").read_text().splitlines()
                             if row.startswith("PPid:")))
            os.kill(shell, signal.SIGKILL)
            owner.wait(timeout=5)
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if process_has_exited(provider):
                    break
                time.sleep(0.02)
            else:
                self.fail("provider survived its registered shell")
        finally:
            if owner.poll() is None:
                owner.kill()
                owner.wait()
            owner.stderr.close()

    def test_copied_tools_and_fake_owner_argv_do_not_grant(self):
        outside = self.base / "copied-tofu"
        shutil.copyfile(self.tofu, outside)
        run = self.run_owner(f'''
with job.start(__file__, SHA, TREE, authority="installed") as context:
    try: context.run([{str(outside)!r}, "output", "tofu/console"], cwd=TREE)
    except ValueError: pass
    else: raise AssertionError("copied tool admitted")
''')
        self.assertEqual(run.returncode, 0, run.stderr)
        # A real Python -c process with the installed owner path as data is
        # not an execution of that owner, even with an exact SHA and socket.
        payload = self.prelude + 'job.start(sys.argv[1], SHA, TREE, authority="installed")'
        fake = subprocess.run([sys.executable, "-I", "-c", payload, str(self.owner), SHA], capture_output=True)
        self.assertNotEqual(fake.returncode, 0)
        self.assertEqual(self.rows(), [])

    def test_no_public_start_registration_or_sudo_grant(self):
        run = subprocess.run([sys.executable, "-I", str(self.helper), "start", SHA], capture_output=True)
        self.assertNotEqual(run.returncode, 0)
        for path in (FILES.parent / "templates").glob("*sudoers*"):
            self.assertNotIn("platform-job-context", path.read_text())


class GrafanaFloor(unittest.TestCase):
    def test_locked_default_preview_only(self):
        source = (FILES / "platform-tofu").read_text()
        body = source.split("\napply() {", 1)[1].split("\n}", 1)[0]
        self.assertEqual(source.count("\n      report_grafana_floor\n"), 1)
        pos = 0
        for step in ('lock "$name"', 'main_source "$sha" "$stack"',
                     'if [ "$stack" = tofu/grafana ] && [ -z "$check" ]',
                     'ordinary Grafana plan refused',
                     'if [ -z "$workspace" ] && [ "${#target[@]}" -eq 0 ]',
                     'report_grafana_floor', 'Apply this plan to'):
            pos = body.index(step, pos) + len(step)

    def test_only_exact_commit_leaves_the_reader(self):
        source = (FILES / "platform-tofu").read_text()
        fn = source[source.index("report_grafana_floor() {"):source.index("\napply() {")]
        # In unprivileged CI the fixture is owned by the test user.
        self.assertIn("info.st_uid == 0", fn)
        fn = fn.replace("info.st_uid == 0", "info.st_uid == os.getuid()")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "grafana")

            def check(expected="unavailable"):
                result = subprocess.run(["bash", "-ec", fn + "\nreport_grafana_floor"],
                                        env={"PATH": os.environ["PATH"], "APPLIED_DIR": tmp},
                                        capture_output=True, text=True, timeout=5, check=True)
                self.assertEqual(result.stdout, "")
                self.assertEqual(result.stderr, "platform-tofu: Grafana runner floor "
                                 "(not an apply receipt): " + expected + "\n")

            check()
            for value in (SHA, SHA + "\n", SHA.upper(), SHA + "\nextra", SHA + "\0", "x" * 100):
                path.write_text(value)
                path.chmod(0o600)
                check(SHA if value in (SHA, SHA + "\n") else "unavailable")
                self.assertEqual(path.read_text(), value)
            path.write_text(SHA)
            path.chmod(0o666)
            check()
            path.chmod(0o600)
            other = Path(tmp, "other")
            os.link(path, other)
            check()
            path.unlink()
            path.symlink_to(other)
            check()
            path.unlink()
            os.mkfifo(path)
            check()


if __name__ == "__main__":
    unittest.main()
