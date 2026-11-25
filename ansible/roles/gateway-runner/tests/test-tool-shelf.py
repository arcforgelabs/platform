#!/usr/bin/env python3
"""The role puts the gateway tools on a shelf per commit (tasks/shelf.yml).

Runs the role's real shelf tasks with Ansible, locally, into a temporary
folder that stands for /opt/platform-tools, /usr/local/sbin and
/usr/local/libexec/platform-runner. Root only, because the tasks make the
files root-owned; it skips otherwise (PLATFORM_TEST_NO_SKIP=1, as in CI,
makes a skip fail). No network, no credentials.

    sudo python3 -I ansible/roles/gateway-runner/tests/test-tool-shelf.py
"""
from hashlib import sha256
from importlib.machinery import SourceFileLoader
from importlib.util import cache_from_source
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import unittest

import yaml

ROLE = Path(__file__).resolve().parents[1]
REPO = ROLE.parents[2]
DEFAULTS = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
SHELF = DEFAULTS["platform_shelf_tools"] + [
    dict(item, dir="sbin", mode="0755") for item in DEFAULTS["platform_mint_scripts"]]
PLAIN = set(DEFAULTS["platform_shelf_plain"])
A, B = "a" * 40, "b" * 40
NO_SKIP = os.environ.get("PLATFORM_TEST_NO_SKIP") == "1"
SHELF_ID = re.compile(r"[0-9a-f]{40}")
PLAYBOOK = """- hosts: localhost
  connection: local
  gather_facts: false
  tasks:
    # As main.yml includes it, and run with --tags shelf as a tools-only role
    # run does: every shelf task must carry the tag.
    - ansible.builtin.include_role:
        name: gateway-runner
        tasks_from: shelf
        apply: {tags: [shelf]}
      tags: [shelf]
"""


def skip(reason):
    if NO_SKIP:
        raise AssertionError(f"would skip: {reason}")
    raise unittest.SkipTest(reason)


def sub(item):
    return "sbin" if item["dir"] == "sbin" else "libexec/platform-runner"


class Host:
    """A temporary host: a repo checkout per commit and the tool paths."""

    def __init__(self, root: Path):
        self.root = root
        self.tools = root / "opt/platform-tools"
        self.sbin = root / "usr/local/sbin"
        self.libexec = root / "usr/local/libexec/platform-runner"
        self.config = root / "etc/arcforge/platform"
        self.config.mkdir(parents=True)
        (root / "play.yml").write_text(PLAYBOOK)

    def checkout(self, name: str, mark: str) -> Path:
        """A checkout named like platform-role-self's, each tool marked."""
        repo = self.root / "role" / name
        for item in SHELF:
            dest = repo / item["src"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(f"{item['dest']} {mark}\n")
        return repo

    def run(self, repo: Path, more: dict | None = None, playbook: Path | None = None) -> str:
        ansible = shutil.which("ansible-playbook")
        if ansible is None:
            skip("ansible-playbook is required")
        extra = {"platform_repo_root": str(repo), "platform_tools_dir": str(self.tools),
                 "platform_sbin_dir": str(self.sbin), "platform_libexec_dir": str(self.libexec),
                 "platform_config_dir": str(self.config), **(more or {})}
        env = dict(os.environ, ANSIBLE_ROLES_PATH=str(REPO / "ansible/roles"),
                   ANSIBLE_NOCOLOR="1", ANSIBLE_RETRY_FILES_ENABLED="0")
        out = subprocess.run([ansible, str(playbook or self.root / "play.yml"), "-i", "localhost,", "-c", "local", "--tags", "shelf", "-e", json.dumps(extra)],
                             capture_output=True, text=True, env=env, cwd=self.root)
        if out.returncode:
            raise AssertionError(out.stdout + out.stderr)
        return out.stdout

    def fixed(self, item) -> Path:
        return (self.sbin if item["dir"] == "sbin" else self.libexec) / item["dest"]

    def current(self) -> str:
        """The id of the shelf current points at, checked."""
        target = Path(os.readlink(self.tools / "current"))
        assert target.parent == self.tools / "releases" and SHELF_ID.fullmatch(target.name), target
        return target.name

    def shelf(self, name: str, item) -> Path:
        return self.tools / "releases" / name / sub(item) / item["dest"]


class ToolShelf(unittest.TestCase):
    def setUp(self):
        if os.geteuid() != 0:
            skip("the shelf tasks make root-owned files")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.host = Host(Path(self.tmp.name))

    def test_a_role_run_fills_its_shelf_and_links_each_fixed_path_through_current(self):
        host = self.host
        # A host from before shelves: every tool is a plain file at its fixed path.
        for item in SHELF:
            host.fixed(item).parent.mkdir(parents=True, exist_ok=True)
            host.fixed(item).write_text("before shelves\n")
        host.run(host.checkout(A, "A"))
        a = host.current()
        # The box user sync runs this role run's commit, also after a tools-only run.
        self.assertEqual((host.config / "box-users-sync.ref").read_text(), A + "\n")
        for item in SHELF:
            with self.subTest(tool=item["dest"]):
                on_shelf = host.shelf(a, item)
                self.assertEqual(on_shelf.read_text(), f"{item['dest']} A\n")
                info = on_shelf.stat()
                self.assertEqual((info.st_uid, oct(stat.S_IMODE(info.st_mode))), (0, oct(int(item["mode"], 8))))
                fixed = host.fixed(item)
                if item["dest"] in PLAIN:
                    self.assertFalse(fixed.is_symlink())
                    self.assertEqual(fixed.read_text(), f"{item['dest']} A\n")
                else:
                    self.assertEqual(os.readlink(fixed), str(host.tools / "current" / sub(item) / item["dest"]))
                    self.assertEqual(os.path.realpath(fixed), str(on_shelf))
        # platform-tofu refuses a tool in a folder that another user can write.
        shelf = host.tools / "releases" / a
        for folder in [host.tools / "releases", shelf, shelf / "sbin", shelf / "libexec",
                       shelf / "libexec/platform-runner", host.sbin, host.libexec]:
            with self.subTest(folder=str(folder)):
                info = folder.stat()
                self.assertEqual((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)), (0, 0, 0o755))

    def test_a_later_run_moves_current_and_leaves_the_old_shelf_as_it_was(self):
        host = self.host
        host.run(host.checkout(A, "A"))
        a = host.current()
        tofu = next(item for item in SHELF if item["dest"] == "platform-tofu")
        started = os.path.realpath(host.fixed(tofu))  # a job that started on A
        host.run(host.checkout(B, "B"))
        b = host.current()
        self.assertNotEqual(a, b)
        self.assertEqual(Path(started).read_text(), "platform-tofu A\n")
        for item in SHELF:
            with self.subTest(tool=item["dest"]):
                self.assertEqual(host.shelf(a, item).read_text(), f"{item['dest']} A\n")
                self.assertEqual(host.fixed(item).read_text(), f"{item['dest']} B\n")

    def test_the_same_commit_again_changes_nothing(self):
        host = self.host
        repo = host.checkout(B, "B")
        host.run(repo)
        recap = host.run(repo)
        self.assertRegex(recap, r"changed=0\s")

    def test_a_new_commit_with_the_same_tools_reuses_their_shelf(self):
        # So the file watch reports a new shelf only when a tool changes.
        host = self.host
        host.run(host.checkout(A, "same"))
        a = host.current()
        out = host.run(host.checkout(B, "same"))
        # Only the box user sync's commit moves (in the config folder); no tool file.
        changed = re.findall(r"TASK \[gateway-runner : ([^\]]+)\][^\n]*\nchanged:", out)
        self.assertEqual(changed, ["Pin the box user sync to this role run's commit"])
        self.assertEqual((host.config / "box-users-sync.ref").read_text(), B + "\n")
        self.assertEqual([p.name for p in (host.tools / "releases").iterdir()], [a])

    def test_octopool_host_release_changes_runner_not_the_timer_source(self):
        host = self.host
        pin = host.config / "box-users-sync.ref"
        old_pin = b"aba85749b4943efe44e22c89d4331be5f578fefd\n"
        pin.write_bytes(old_pin)
        pin.chmod(0o644)
        repo = host.checkout(B, "fixture")  # actual installer uses a 40-hex directory
        for item in SHELF:
            shutil.copyfile(REPO / item["src"], repo / item["src"])
        play = REPO / "ansible/playbooks/gateway-runner.yml"
        selected = {"target": "localhost", "platform_runner_release": "octopool-1626"}
        # platform-role-self retains a separate unpacked checkout per commit.
        # Build the installed host from #1607, not the moving ordinary inputs.
        base_sha = old_pin.decode().strip()
        base = repo.parent / base_sha
        def stage(relative):
            fixture = REPO / ".test-shelf-1607" / relative
            path = base / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(fixture.read_bytes() if fixture.is_file() else subprocess.check_output(
                ["git", "show", f"{base_sha}:{relative}"], cwd=REPO))
            return path
        role = ROLE.relative_to(REPO)
        defaults = yaml.safe_load(stage(role / "defaults/main.yml").read_bytes())
        tools = defaults["platform_shelf_tools"] + [dict(t, dir="sbin", mode="0755") for t in defaults["platform_mint_scripts"]]
        self.assertEqual(len(tools), 45)
        stage(role / "files/platform-operator-command")
        stage(role / "templates/openclaw-operator-sudoers.j2")
        # Model the fixed layout on an already installed gateway. Only the
        # selected destination is writable; the old shelf is retained.
        old = "16613ed291fabe040774b454d504f9cff45e87e3"
        current = host.tools / "current"
        for item in tools:
            fixed = host.fixed(item)
            fixed.parent.mkdir(parents=True, exist_ok=True)
            on_shelf = host.shelf(old, item)
            on_shelf.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(stage(item["src"]), on_shelf)
            on_shelf.chmod(int(item["mode"], 8))
            if item["dest"] in defaults["platform_shelf_plain"]:
                shutil.copy2(on_shelf, fixed)
            else:
                fixed.symlink_to(current / sub(item) / item["dest"])
        for folder in [host.tools, host.sbin, host.libexec, *(p for p in host.tools.rglob("*") if p.is_dir())]:
            folder.chmod(0o755)
        current.symlink_to(host.tools / "releases" / old)
        # The installer can read this 0700 file, but must never fix it.
        token = host.libexec / "platform-github-token"
        reviewed = token.read_bytes()
        token.write_bytes(b"drift\n")
        plan = host.libexec / "platform-plan-source"
        plan.chmod(0o755)
        with self.assertRaises(AssertionError) as refusal:
            host.run(repo, selected, play)
        for path in (token, plan):
            self.assertIn(f"failed: [localhost] (item={path.name})", str(refusal.exception))
        self.assertRegex(str(refusal.exception), r"changed=0\s")
        self.assertEqual(stat.S_IMODE(plan.stat().st_mode), 0o755)
        self.assertEqual(token.read_bytes(), b"drift\n")
        self.assertEqual(host.current(), old)
        self.assertEqual(list((host.tools / "releases").iterdir()), [current.resolve()])
        self.assertEqual(pin.read_bytes(), old_pin)
        token.write_bytes(reviewed)
        plan.chmod(0o700)
        old_helper = current.resolve() / "sbin/platform-customer-gateway"
        old_bytes = old_helper.read_bytes()
        old_helper.write_bytes(b"old shelf drift\n")
        with self.assertRaisesRegex(AssertionError, r"failed: \[localhost\] \(item=platform-customer-gateway\)"):
            host.run(repo, selected, play)
        self.assertEqual(old_helper.read_bytes(), b"old shelf drift\n")
        self.assertEqual(host.current(), old)
        self.assertEqual(list((host.tools / "releases").iterdir()), [current.resolve()])
        old_helper.write_bytes(old_bytes)
        old_root = current.resolve()
        caches = {}
        # Exercise the #1607 extensionless SourceFileLoader path, not made-up
        # .pyc names. get_code compiles the source without executing the tool.
        mask = os.umask(0o022)
        try:
            for src in (old_helper, old_root / "libexec/platform-runner/platform-github-token"):
                SourceFileLoader(src.name, str(src)).get_code(src.name)
                cache = Path(cache_from_source(str(src)))
                caches[cache] = cache.read_bytes()
        finally:
            os.umask(mask)
        cache = next(iter(caches))
        cache.write_bytes(caches[cache] + b"unexpected trailer")
        with self.assertRaisesRegex(AssertionError, "Unexpected runtime cache bytes"):
            host.run(repo, selected, play)
        self.assertEqual(host.current(), old)
        self.assertEqual(list(old_root.parent.iterdir()), [old_root])
        self.assertEqual(cache.read_bytes(), caches[cache] + b"unexpected trailer")
        cache.write_bytes(caches[cache])
        host.run(repo, selected, play)
        self.assertEqual(host.current(), "4386f01ca91031c70b9b770cb719bdba5a3c588d")
        self.assertEqual({p.relative_to(current.resolve()).as_posix() for p in current.resolve().rglob("*") if p.is_file()},
                         {f"{sub(t)}/{t['dest']}" for t in tools})
        self.assertFalse(list(current.resolve().rglob("__pycache__")))
        self.assertEqual({p: p.read_bytes() for p in caches}, caches)
        self.assertEqual(sha256((host.sbin / "platform-customer-gateway").read_bytes()).hexdigest(),
                         "63ae872a81a488e3a3f55d7f644dd45a670b703e8441229fcca246d2795f26a9")
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, selected, play), r"changed=0\s")
        destination = current.resolve()
        next_release = {**selected, "platform_runner_release": "clawhub-allowlist"}

        def cache_role_self(shelf):
            source = shelf / "sbin/platform-role-self"
            mask = os.umask(0o077)
            try:
                SourceFileLoader(source.name, str(source)).get_code(source.name)
            finally:
                os.umask(mask)
            cache = Path(cache_from_source(str(source)))
            self.assertEqual(stat.S_IMODE(cache.parent.stat().st_mode), 0o700)
            return cache

        old_cache = cache_role_self(destination)
        host.run(repo, next_release, play)
        self.assertEqual(host.current(), "9a68d104aa262c526dcb5e37db71aff693dbec54")
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertEqual(
            {p.relative_to(current.resolve()).as_posix() for p in current.resolve().rglob("*")
             if p.is_file() and p.read_bytes() != (destination / p.relative_to(current.resolve())).read_bytes()},
            {"sbin/platform-tofu"},
        )
        active_cache = cache_role_self(current.resolve())
        self.assertRegex(host.run(repo, next_release, play), r"changed=0\s")
        active_cache.write_bytes(active_cache.read_bytes() + b"unexpected trailer")
        with self.assertRaisesRegex(AssertionError, "Unexpected runtime cache bytes"):
            host.run(repo, next_release, play)
        self.assertEqual(current.resolve(), active_cache.parents[2])
        active_cache.write_bytes(active_cache.read_bytes()[:-len(b"unexpected trailer")])
        clawhub = current.resolve()
        binding = {**selected, "platform_runner_release": "binding-field-1666"}
        host.run(repo, binding, play)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (clawhub / sub(item) / item['dest']).read_bytes()},
            {"sbin/platform-customer-gateway"},
        )
        self.assertIn(b"c235hc own-state binding mismatch:", host.shelf(host.current(), next(
            item for item in tools if item['dest'] == 'platform-customer-gateway')).read_bytes())
        self.assertRegex(host.run(repo, binding, play), r"changed=0\s")
        current.unlink()
        current.symlink_to(clawhub)
        pilot = {**selected, "platform_runner_release": "docs-site-openbao-install"}
        fixed = [host.fixed(item) for item in tools]
        links = {path: os.readlink(path) for path in fixed if path.is_symlink()}
        host.run(repo, pilot, play)
        pilot_shelf = current.resolve()
        self.assertEqual(host.current(), "e1c9a6746ddc6e40b496522dacac70c859d2b1c9")
        reader = pilot_shelf / "libexec/platform-runner/platform-stack-keys"
        self.assertEqual(reader.read_bytes(), (ROLE / "files/platform-stack-keys").read_bytes())
        self.assertEqual(stat.S_IMODE(reader.stat().st_mode), 0o700)
        self.assertFalse((host.libexec / reader.name).exists())
        self.assertEqual({path: os.readlink(path) for path in links}, links)
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (clawhub / sub(item) / item['dest']).read_bytes()},
            {"sbin/place-key", "sbin/mint-token"},
        )
        self.assertRegex(host.run(repo, pilot, play), r"changed=0\s")
        reader.chmod(0o755)
        with self.assertRaisesRegex(AssertionError, r"failed: \[localhost\] \(item=platform-stack-keys\)"):
            host.run(repo, pilot, play)
        self.assertEqual(current.resolve(), pilot_shelf)
        reader.chmod(0o700)
        current.unlink()
        current.symlink_to(clawhub)
        combined = {**selected, "platform_runner_release": "c235hc-combined"}
        host.run(repo, combined, play)
        combined_shelf = current.resolve()
        self.assertEqual(host.current(), "4f3756885dd5bd32b006fc556fd146a20b93b61f")
        # The pilot on the installed c235hc shelf (#1674): only the pilot's tools move.
        pilot_on_combined = {**selected, "platform_runner_release": "docs-site-openbao-combined"}
        host.run(repo, pilot_on_combined, play)
        self.assertEqual(host.current(), "5b266e5c5a298cdc675f89abe4ac564219d128db")
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (combined_shelf / sub(item) / item['dest']).read_bytes()},
            {"sbin/place-key", "sbin/mint-token"},
        )
        reader = current.resolve() / "libexec/platform-runner/platform-stack-keys"
        self.assertEqual(reader.read_bytes(), (ROLE / "files/platform-stack-keys").read_bytes())
        self.assertEqual(stat.S_IMODE(reader.stat().st_mode), 0o700)
        self.assertFalse((host.libexec / reader.name).exists())
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, pilot_on_combined, play), r"changed=0\s")
        current.unlink()
        current.symlink_to(combined_shelf)
        # The pilot and the #1686 repair helper in one install from 4f375688.
        diagnostics = {**selected, "platform_runner_release": "docs-site-pilot-diagnostics"}
        host.run(repo, diagnostics, play)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (combined_shelf / sub(item) / item['dest']).read_bytes()},
            {"sbin/place-key", "sbin/mint-token", "sbin/platform-reviewed-apply"},
        )
        self.assertEqual(
            host.shelf(host.current(), next(item for item in tools if item['dest'] == 'platform-reviewed-apply')).read_bytes(),
            (ROLE / "releases/c235hc-gateway-batch-2/platform-reviewed-apply").read_bytes())
        reader = current.resolve() / "libexec/platform-runner/platform-stack-keys"
        self.assertEqual(stat.S_IMODE(reader.stat().st_mode), 0o700)
        self.assertFalse((host.libexec / reader.name).exists())
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, diagnostics, play), r"changed=0\s")
        current.unlink()
        current.symlink_to(combined_shelf)
        # Release 2 from 4f375688: also the #1628 probe and #1681's key-window routes.
        batch = {**selected, "platform_runner_release": "c235hc-gateway-batch-2"}
        host.run(repo, batch, play)
        self.assertEqual(host.current(), "050ab72f619bddcdfaa70cb6bbfdddafc87d0abf")
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (combined_shelf / sub(item) / item['dest']).read_bytes()},
            {"sbin/place-key", "sbin/mint-token", "sbin/platform-reviewed-apply",
             "sbin/platform-customer-gateway", "sbin/platform-key-window"},
        )
        reader = current.resolve() / "libexec/platform-runner/platform-stack-keys"
        self.assertEqual(stat.S_IMODE(reader.stat().st_mode), 0o700)
        self.assertFalse((host.libexec / reader.name).exists())
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, batch, play), r"changed=0\s")
        # Release 3 and release 4 each start from the batch-2 shelf 050ab72f, which
        # already holds the pilot's private tool. Release 3 changes only the repair
        # helper; release 4 also adds the Chatwoot support desk's admission (#1705, #1710).
        batch2_shelf = current.resolve()
        batch3 = {**selected, "platform_runner_release": "c235hc-gateway-batch-3"}
        host.run(repo, batch3, play)
        self.assertEqual(host.current(), "4879fe3c6e6f43810c1634b19033aa5d47f68023")
        current.unlink()
        current.symlink_to(batch2_shelf)
        batch4 = {**selected, "platform_runner_release": "c235hc-gateway-batch-4"}
        host.run(repo, batch4, play)
        self.assertEqual(host.current(), "9331f25b80d8ac7248282f170a0c003fe1b55931")
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (batch2_shelf / sub(item) / item['dest']).read_bytes()},
            {"sbin/platform-tofu", "sbin/platform-reviewed-plan", "sbin/platform-reviewed-apply",
             "sbin/platform-key-window", "sbin/platform-stack-setup", "sbin/mint-token", "sbin/place-key",
             "sbin/platform-order-setup"},
        )
        for item in tools:
            if item['dest'] in ('platform-tofu', 'mint-token', 'place-key', 'platform-order-setup'):
                self.assertIn(b"chatwoot", host.shelf(host.current(), item).read_bytes())
        reader = current.resolve() / "libexec/platform-runner/platform-stack-keys"
        self.assertEqual(stat.S_IMODE(reader.stat().st_mode), 0o700)
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, batch4, play), r"changed=0\s")
        # Release 5 starts from the batch-4 shelf: only the Vultr users apply guard, the
        # owner key check (Deploy #1701) and the staff adoption build before the Owner joins.
        batch4_shelf = current.resolve()
        batch5 = {**selected, "platform_runner_release": "c235hc-gateway-batch-5"}
        host.run(repo, batch5, play)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (batch4_shelf / sub(item) / item['dest']).read_bytes()},
            {"sbin/platform-reviewed-apply", "sbin/platform-order-setup", "sbin/platform-customer-gateway",
             "libexec/platform-runner/platform-order-runner"},
        )
        self.assertEqual(host.current(), "62b3599998c248e294c36f6b2091f27fa76bb626")
        self.assertIn(b"EXACT", host.shelf(host.current(), next(
            item for item in tools if item['dest'] == 'platform-reviewed-apply')).read_bytes())
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, batch5, play), r"changed=0\s")
        # Release 6 starts from the batch-5 shelf: only the device jobs (#1729).
        batch5_shelf = current.resolve()
        batch6 = {**selected, "platform_runner_release": "c235hc-gateway-batch-6"}
        host.run(repo, batch6, play)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (batch5_shelf / sub(item) / item['dest']).read_bytes()},
            {"sbin/platform-customer-gateway", "libexec/platform-runner/platform-backup-runner"},
        )
        self.assertEqual(host.current(), "e67cf4a2d1f96a14c8542ac6177672db556d3ddb")
        self.assertIn(b"device-jobs", host.shelf(host.current(), next(
            item for item in tools if item['dest'] == 'platform-customer-gateway')).read_bytes())
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, batch6, play), r"changed=0\s")
        # Release 7 starts from the batch-6 shelf: only the #1722 hooks apply route.
        batch6_shelf = current.resolve()
        batch7 = {**selected, "platform_runner_release": "c235hc-gateway-batch-7"}
        host.run(repo, batch7, play)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (batch6_shelf / sub(item) / item['dest']).read_bytes()},
            {"sbin/platform-reviewed-apply", "sbin/platform-tofu"},
        )
        self.assertEqual(host.current(), "459d435b035da88553e2555bd8486e35516bc9c9")
        self.assertIn(b"hooks_counts", host.shelf(host.current(), next(
            item for item in tools if item['dest'] == 'platform-reviewed-apply')).read_bytes())
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, batch7, play), r"changed=0\s")
        # Release 8 starts from the batch-7 shelf: only the device modes' id (#1752).
        batch7_shelf = current.resolve()
        batch8 = {**selected, "platform_runner_release": "c235hc-gateway-batch-8"}
        host.run(repo, batch8, play)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (batch7_shelf / sub(item) / item['dest']).read_bytes()},
            {"sbin/platform-customer-gateway"},
        )
        self.assertEqual(host.current(), "8cdcc7a7c655e4123032b34adae681f0a5687f13")
        self.assertIn(b"with_point", host.shelf(host.current(), next(
            item for item in tools if item['dest'] == 'platform-customer-gateway')).read_bytes())
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, batch8, play), r"changed=0\s")
        # Release 9 installs over the batch-7 shelf (batch-8 never ran on the gateway):
        # batch-8's device modes and the hooks DNS computed fields.
        current.unlink()
        current.symlink_to(batch7_shelf)
        batch9 = {**selected, "platform_runner_release": "c235hc-gateway-batch-9"}
        host.run(repo, batch9, play)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (batch7_shelf / sub(item) / item['dest']).read_bytes()},
            {"sbin/platform-customer-gateway", "sbin/platform-reviewed-apply"},
        )
        self.assertEqual(host.current(), "9286476775022d252b7ea17881584e6ba45a6ad9")
        self.assertIn(b"provider-computed", host.shelf(host.current(), next(
            item for item in tools if item['dest'] == 'platform-reviewed-apply')).read_bytes())
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, batch9, play), r"changed=0\s")
        # Release 10 starts from the batch-9 shelf: only the hooks tunnel computed fields.
        batch9_shelf = current.resolve()
        batch10 = {**selected, "platform_runner_release": "c235hc-gateway-batch-10"}
        host.run(repo, batch10, play)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (batch9_shelf / sub(item) / item['dest']).read_bytes()},
            {"sbin/platform-reviewed-apply"},
        )
        self.assertEqual(host.current(), "f89345573b8af2ee22628c50453efc536e542dcb")
        self.assertIn(b'"created_at", "source", "version"', host.shelf(host.current(), next(
            item for item in tools if item['dest'] == 'platform-reviewed-apply')).read_bytes())
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, batch10, play), r"changed=0\s")
        # Release 11 starts from the batch-10 shelf: the promoted cut for orders (#1758).
        batch10_shelf = current.resolve()
        batch11 = {**selected, "platform_runner_release": "c235hc-gateway-batch-11"}
        host.run(repo, batch11, play)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (batch10_shelf / sub(item) / item['dest']).read_bytes()},
            {"sbin/platform-customer-gateway", "libexec/platform-runner/platform-order-runner"},
        )
        self.assertEqual(host.current(), "f9979d93115bd62bd1012c449081c1cfecb1a1f8")
        self.assertIn(b"overlay_customers", host.shelf(host.current(), next(
            item for item in tools if item['dest'] == 'platform-customer-gateway')).read_bytes())
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, batch11, play), r"changed=0\s")
        # Release 12 starts from the batch-11 shelf: the hooks name of the older boxes (#1783).
        batch11_shelf = current.resolve()
        batch12 = {**selected, "platform_runner_release": "c235hc-gateway-batch-12"}
        host.run(repo, batch12, play)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (batch11_shelf / sub(item) / item['dest']).read_bytes()},
            {"sbin/platform-reviewed-apply"},
        )
        self.assertEqual(host.current(), "f50c8f29ca67b22936499fdbaa4bd109b026269f")
        self.assertIn(b"SHARED_HOOKS", host.shelf(host.current(), next(
            item for item in tools if item['dest'] == 'platform-reviewed-apply')).read_bytes())
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, batch12, play), r"changed=0\s")
        # Release 14 starts from the batch-13 shelf: the rebuildable gateway (#1785).
        host.run(repo, {**selected, "platform_runner_release": "c235hc-gateway-batch-13"}, play)
        batch13_shelf = current.resolve()
        batch14 = {**selected, "platform_runner_release": "c235hc-gateway-batch-14"}
        host.run(repo, batch14, play)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (batch13_shelf / sub(item) / item['dest']).read_bytes()},
            {"libexec/platform-runner/platform-order-runner", "libexec/platform-runner/platform-box-users-sync"},
        )
        self.assertEqual(host.current(), "0ac2e3f3744c724f54485303cb172e3024115d2b")
        self.assertIn(b"def resume(", host.shelf(host.current(), next(
            item for item in tools if item['dest'] == 'platform-order-runner')).read_bytes())
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, batch14, play), r"changed=0\s")
        # Release 15 starts from the batch-14 shelf: the router models of the boxes
        # (#1791, #1792, #1815), a grant per provider and the two new key slots.
        batch14_shelf = current.resolve()
        batch15 = {**selected, "platform_runner_release": "c235hc-gateway-batch-15"}
        host.run(repo, batch15, play)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (batch14_shelf / sub(item) / item['dest']).read_bytes()},
            {"libexec/platform-runner/platform-clawrouter", "sbin/platform-order-setup", "sbin/place-key"},
        )
        self.assertEqual(host.current(), "0fc0b84ded067de869fa39fb6d7eacf3295bbfb9")
        self.assertIn(b"def refresh_boxes(", host.shelf(host.current(), next(
            item for item in tools if item['dest'] == 'platform-clawrouter')).read_bytes())
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, batch15, play), r"changed=0\s")
        # Release 16 starts from the batch-15 shelf: the c235hc hooks job (#1823, Deploy #1790).
        batch15_shelf = current.resolve()
        batch16 = {**selected, "platform_runner_release": "c235hc-gateway-batch-16"}
        host.run(repo, batch16, play)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (batch15_shelf / sub(item) / item['dest']).read_bytes()},
            {"sbin/platform-reviewed-apply"},
        )
        self.assertEqual(host.current(), "71606ab10c2dac34aea5bb8697f0c2f32e511979")
        self.assertIn(b"not counting and not repair and not hooks", host.shelf(host.current(), next(
            item for item in tools if item['dest'] == 'platform-reviewed-apply')).read_bytes())
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, batch16, play), r"changed=0\s")
        # Release 17 starts from the batch-16 shelf: the box online light (#1720, Deploy #1833).
        batch16_shelf = current.resolve()
        batch17 = {**selected, "platform_runner_release": "c235hc-gateway-batch-17"}
        host.run(repo, batch17, play)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (batch16_shelf / sub(item) / item['dest']).read_bytes()},
            {"sbin/platform-console", "sbin/place-key"},
        )
        self.assertEqual(host.current(), "9e0b1a69ac96e80af564736d360e047c4df94a37")
        self.assertIn(b"box-status-values", host.shelf(host.current(), next(
            item for item in tools if item['dest'] == 'platform-console')).read_bytes())
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, batch17, play), r"changed=0\s")
        current.unlink()
        current.symlink_to(clawhub)
        audit = {**selected, "platform_runner_release": "bubblewrap-audit-1628"}
        host.run(repo, audit, play)
        self.assertEqual(host.current(), "63038a8c37e3e59c8bce2a93946ccd5e35e4f3ae")
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (clawhub / sub(item) / item['dest']).read_bytes()},
            {"sbin/platform-customer-gateway"},
        )
        self.assertRegex(host.run(repo, audit, play), r"changed=0\s")

        boat = {**selected, "platform_runner_release": "boat-key-1645"}
        audit_shelf = current.resolve()
        old_place_key = audit_shelf / "sbin/place-key"
        old_place_key_bytes = old_place_key.read_bytes()
        fixed_place_key = host.sbin / "place-key"
        place_key_link = os.readlink(fixed_place_key)
        existing_shelves = set(audit_shelf.parent.iterdir())

        old_place_key.write_bytes(old_place_key_bytes + b"unexpected trailer")
        with self.assertRaisesRegex(AssertionError, r"failed: \[localhost\] \(item=place-key\)"):
            host.run(repo, boat, play)
        self.assertEqual(current.resolve(), audit_shelf)
        self.assertEqual(set(audit_shelf.parent.iterdir()), existing_shelves)
        self.assertEqual(old_place_key.read_bytes(), old_place_key_bytes + b"unexpected trailer")
        old_place_key.write_bytes(old_place_key_bytes)

        fixed_place_key.unlink()
        fixed_place_key.symlink_to(old_place_key)
        with self.assertRaisesRegex(AssertionError, r"failed: \[localhost\] \(item=place-key\)"):
            host.run(repo, boat, play)
        self.assertEqual(current.resolve(), audit_shelf)
        self.assertEqual(set(audit_shelf.parent.iterdir()), existing_shelves)
        self.assertEqual(os.readlink(fixed_place_key), str(old_place_key))
        fixed_place_key.unlink()
        fixed_place_key.symlink_to(place_key_link)

        host.run(repo, boat, play)
        boat_shelf = current.resolve()
        self.assertNotEqual(boat_shelf, audit_shelf)
        self.assertEqual(
            {f"{sub(item)}/{item['dest']}" for item in tools
             if host.shelf(host.current(), item).read_bytes()
             != (audit_shelf / sub(item) / item['dest']).read_bytes()},
            {"sbin/place-key"},
        )
        self.assertEqual((boat_shelf / "sbin/place-key").read_bytes(),
                         (ROLE / "releases/boat-key-1645/place-key").read_bytes())
        self.assertEqual(old_place_key.read_bytes(), old_place_key_bytes)
        self.assertEqual({path: os.readlink(path) for path in links}, links)
        self.assertEqual(pin.read_bytes(), old_pin)
        self.assertRegex(host.run(repo, boat, play), r"changed=0\s")
        old_cache.unlink()
        old_cache.parent.rmdir()
        on_shelf = destination / "libexec/platform-runner/platform-github-token"
        current.unlink()
        current.symlink_to(host.tools / "releases" / old)
        destination_cache = destination / "sbin/__pycache__"
        destination_cache.mkdir(mode=0o755)
        with self.assertRaisesRegex(AssertionError, "Reject every entry outside the reviewed shelf"):
            host.run(repo, selected, play)
        self.assertTrue(destination_cache.is_dir())
        self.assertEqual(host.current(), old)
        destination_cache.rmdir()
        on_shelf.write_bytes(b"partial shelf\n")
        with self.assertRaisesRegex(AssertionError, r"failed: \[localhost\] \(item=platform-github-token\)"):
            host.run(repo, selected, play)
        self.assertEqual(on_shelf.read_bytes(), b"partial shelf\n")
        self.assertEqual(host.current(), old)
        pin.write_text(B + "\n")
        with self.assertRaisesRegex(AssertionError, "box user sync pin is missing or differs"):
            host.run(repo, selected, play)
        self.assertEqual(pin.read_text(), B + "\n")  # no repair of customer state

    def test_a_changed_mode_is_a_new_shelf(self):
        host = self.host
        host.run(host.checkout(A, "same"))
        a = host.current()
        extra = {"platform_shelf_tools": [dict(t, mode="0750") if t["dest"] == "platform-order-runner" else t
                                          for t in DEFAULTS["platform_shelf_tools"]]}
        host.run(host.checkout(B, "same"), extra)
        self.assertNotEqual(host.current(), a)


class ShelfList(unittest.TestCase):
    def test_every_shelf_tool_is_in_the_repo(self):
        for item in SHELF:
            with self.subTest(tool=item["dest"]):
                self.assertTrue((REPO / item["src"]).is_file())
                self.assertIn(item["dir"], ("sbin", "libexec"))
        self.assertEqual(len({item["dest"] for item in SHELF}), len(SHELF))
        self.assertLessEqual(PLAIN, {item["dest"] for item in SHELF})

    def test_only_the_shelf_installs_a_tool_at_a_fixed_path(self):
        # Kept out of the shelf on purpose: the certificate operator's command
        # and pickup (their own route) and the secret register reader, which
        # calls no other tool.
        allowed = {"platform-operator-command", "platform-device-pickup", "platform-secret-register"}
        fixed = re.compile(r"dest: \"?(/usr/local/sbin/|\{\{ platform_libexec_dir \}\}/|/usr/local/libexec/platform-runner/)([\w.-]+)")
        for tasks in sorted((ROLE / "tasks").glob("*.yml")):
            if tasks.name == "shelf.yml":
                continue
            for match in fixed.finditer(tasks.read_text()):
                with self.subTest(tasks=tasks.name, tool=match.group(2)):
                    self.assertIn(match.group(2), allowed)

    def test_every_tool_a_caller_names_is_on_the_shelf(self):
        # A script's own-shelf paths, the unit files and the sudo rules. A tool
        # missing from the list would leave a link that points at nothing.
        on_shelf = {(sub(item), item["dest"]) for item in SHELF}
        plain = {("libexec/platform-runner", "platform-operator-command"), ("sbin", "platform-device-pickup"),
                 ("libexec/platform-runner", "platform-secret-register")}
        sources = [p for p in (ROLE / "files").glob("platform-*") if p.is_file()]
        sources += [REPO / item["src"] for item in DEFAULTS["platform_mint_scripts"]]
        named = set()
        for path in sources:
            text = path.read_text()
            named |= {("sbin", n) for n in re.findall(r"(?:\{TOOLS\}|\$TOOLS)/sbin/([\w.-]+)", text)}
            named |= {("libexec/platform-runner", n) for n in re.findall(
                r"(?:(?:\{TOOLS\}|\$TOOLS)/libexec/platform-runner|\{LIBEXEC\}|\$LIBEXEC)/([\w.-]+)", text)}
        for path in [*(ROLE / "files").glob("*.service"), *(ROLE / "templates").glob("*.j2"),
                     ROLE / "files/platform-operator-command"]:
            named |= set(re.findall(r"/usr/local/(sbin|libexec/platform-runner)/([\w.-]+)", path.read_text()))
        self.assertGreater(len(named), 15)
        for place in sorted(named):
            with self.subTest(tool="/".join(place)):
                self.assertIn(place, on_shelf | plain)

    def test_a_job_finds_bare_tool_names_on_its_own_shelf_first(self):
        source = (ROLE / "files/platform-role-self").read_text()
        for where, first in [(f"/opt/platform-tools/releases/{A}/sbin/platform-role-self", f"/opt/platform-tools/releases/{A}/sbin"),
                             ("/usr/local/sbin/platform-role-self", "/usr/local/sbin")]:
            with self.subTest(where=where):
                names = {"__file__": where, "__name__": "platform_role_self_test"}
                exec(compile(source, where, "exec"), names)
                self.assertEqual(names["PATH"].split(":")[:2], ["/opt/platform-tools/bin", first])
                self.assertIn("/usr/local/sbin", names["PATH"].split(":"))

    def test_main_includes_the_shelf_with_its_tag_and_nothing_else_has_it(self):
        # A tools-only role run checks every task but the shelf, then runs only
        # tag shelf: a task tagged shelf or always anywhere else would run unchecked.
        def tasks_in(items):
            for task in items or []:
                yield task
                for key in ("block", "rescue", "always"):
                    yield from tasks_in(task.get(key))

        def tags(task):
            value = task.get("tags", [])
            return {value} if isinstance(value, str) else set(value)

        found = []
        for path in sorted((ROLE / "tasks").glob("*.yml")):
            for task in tasks_in(yaml.safe_load(path.read_text())):
                if tags(task) & {"shelf", "always", "never"}:
                    found.append((path.name, task))
        self.assertEqual(len(found), 1, [name for name, _ in found])
        name, task = found[0]
        include = task["ansible.builtin.include_tasks"]
        self.assertEqual((name, tags(task), include["file"], include["apply"]["tags"]),
                         ("main.yml", {"shelf"}, "shelf.yml", ["shelf"]))

    def test_check_mode_reads_what_it_needs_and_shows_skipped_changes(self):
        # In check mode a command or shell task is skipped unless it says
        # check_mode: false (a read) or has creates or removes. A skipped read
        # breaks the tasks that use its result; a skipped change looks clean,
        # so a debug task after it must report it in check mode.
        def tasks_in(items):
            for task in items or []:
                yield task
                for key in ("block", "rescue", "always"):
                    yield from tasks_in(task.get(key))

        for path in sorted((ROLE / "tasks").glob("*.yml")):
            tasks = list(tasks_in(yaml.safe_load(path.read_text())))
            for n, task in enumerate(tasks):
                module = next((k for k in task if k in ("ansible.builtin.command", "ansible.builtin.shell")), None)
                if module is None:
                    continue
                args = task[module] if isinstance(task[module], dict) else {}
                if "creates" in args or "removes" in args or "not ansible_check_mode" in str(task.get("when", "")):
                    continue
                with self.subTest(tasks=path.name, task=task["name"]):
                    if task.get("changed_when") is False:
                        # A read whose result a later task uses must run in check
                        # mode too. One with no result (a step that never reports
                        # a change, such as systemd-tmpfiles --create) may skip.
                        if "register" in task:
                            self.assertIs(task.get("check_mode"), False, "a read must run in check mode too")
                    else:
                        guard = tasks[n + 1] if n + 1 < len(tasks) else {}
                        self.assertIn("ansible.builtin.debug", guard)
                        self.assertIs(guard.get("changed_when"), True)
                        self.assertIn("ansible_check_mode", str(guard.get("when")))

    def test_current_moves_only_after_every_tool_is_on_the_shelf(self):
        names = [task["name"] for task in yaml.safe_load((ROLE / "tasks/shelf.yml").read_text())]
        self.assertLess(names.index("Put each gateway tool on this run's shelf"), names.index("Point current at this shelf"))
        self.assertLess(names.index("Point current at this shelf"), names.index("Link each fixed tool path through current"))


if __name__ == "__main__":
    unittest.main()
