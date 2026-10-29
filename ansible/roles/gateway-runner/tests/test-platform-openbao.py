#!/usr/bin/env python3
"""Offline tests for platform-openbao: python3 ansible/roles/gateway-runner/tests/test-platform-openbao.py"""
import contextlib
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shlex
import shutil
import stat
import subprocess
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = os.path.join(HERE, "..", "files")
LIB = os.path.join(HERE, "..", "..", "..", "..", "scripts", "openbao", "lib.sh")


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


po = load("platform_openbao", os.path.join(FILES, "platform-openbao"))
SHA = "a" * 40

# The bootstrap step as a fake script: writes one SOPS-shaped file to the
# folder that platform-openbao gives it, and leaves one file in the tree.
FAKE_BOOTSTRAP = """#!/bin/sh
set -e
umask 077
mkdir -p "$PLATFORM_OPENBAO_OUT/secrets/openbao"
printf 'seal_key_b64: ENC[x]\\nsops:\\n  age: []\\n' > "$PLATFORM_OPENBAO_OUT/secrets/openbao/seal-key.sops.yaml"
pwd > ran-in
"""


class PlatformOpenbaoTests(unittest.TestCase):
    def test_step_table_is_fixed(self):
        self.assertEqual(sorted(po.STEPS), ["bootstrap", "drill", "gate", "init", "playbook", "staff"])
        self.assertNotIn("publish", po.STEPS)
        self.assertEqual(po.STEPS["playbook"], ("ansible", ["ansible-playbook", "playbooks/openbao.yml"]))
        self.assertEqual(po.STEPS["init"], ("", ["scripts/openbao/init.sh"]))
        self.assertEqual(po.STEPS["staff"], ("", ["scripts/openbao/configure-staff.sh"]))

    def test_argv_takes_one_known_step_and_one_commit(self):
        with mock.patch.object(po.os, "geteuid", return_value=0):
            for argv in ([], ["init"], [SHA], ["shell", SHA], ["init", SHA[:39]], ["init", SHA, "-e"],
                         ["init", "main"], ["../init", SHA], ["init", SHA.upper()]):
                with self.assertRaises(SystemExit, msg=argv):
                    po.main(argv)

    def test_root_only(self):
        with mock.patch.object(po.os, "geteuid", return_value=1000):
            with self.assertRaises(SystemExit):
                po.main(["init", SHA])

    def test_refused_when_the_commit_is_not_on_main(self):
        rs, work = self.fake_role_self(on_main_status="behind")
        with self.patched(rs, work):
            self.assertEqual(po.main(["bootstrap", SHA]), 1)
        self.assertFalse(os.path.exists(os.path.join(work, "out")))

    def test_runs_the_fixed_step_in_the_tree_and_lists_the_files(self):
        rs, work = self.fake_role_self()
        with self.patched(rs, work):
            self.assertEqual(po.main(["bootstrap", SHA]), 0)
        tree = os.path.join(work, "src", SHA)
        with open(os.path.join(tree, "ran-in")) as f:
            self.assertEqual(f.read().strip(), os.path.realpath(tree))
        out = os.path.join(work, "out", f"{SHA}-bootstrap")
        made = os.path.join(out, "secrets", "openbao", "seal-key.sops.yaml")
        self.assertTrue(os.path.isfile(made))
        # The source tree stays root-only; the encrypted output is readable.
        self.assertEqual(stat.S_IMODE(os.stat(tree).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(out).st_mode), 0o755)
        # The step runs under umask 077 (lib.sh); the operator must still
        # read the SOPS file and every folder above it.
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(made)).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.stat(made).st_mode), 0o644)

    def test_the_step_gets_the_gateways_sops_key(self):
        # The playbook reads the seal key id with sops on the gateway
        # (Deploy #407): without SOPS_AGE_KEY_FILE, sops exits 128.
        rs, work = self.fake_role_self(extra="printf '%s' \"${SOPS_AGE_KEY_FILE:-}\" > key-env\n")
        with self.patched(rs, work):
            self.assertEqual(po.main(["bootstrap", SHA]), 0)
        with open(os.path.join(work, "src", SHA, "key-env")) as f:
            self.assertEqual(f.read(), "/etc/arcforge/secrets/sops/platform.agekey")

    def test_staff_exports_server_address_from_clean_environment_and_keeps_local_override(self):
        rs, work = self.fake_role_self()
        self.addCleanup(shutil.rmtree, work)
        tools = Path(work) / "bin"
        tools.mkdir()
        openssl = shlex.quote(shutil.which("openssl"))
        private = subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt",
                                  "ec_paramgen_curve:P-256"], check=True, capture_output=True).stdout
        public = subprocess.run(["openssl", "pkey", "-pubout"], input=private,
                                check=True, capture_output=True).stdout.decode()
        # Observe the exported address at a real child boundary. Keep the hold.
        (tools / "openssl").write_text(
            '#!/bin/sh\nprintf "%s" "${BAO_ADDR-}" > "$0.addr"\n'
            f'exec {openssl} "$@"\n')
        (tools / "tailscale").write_text(
            '#!/bin/sh\n[ "$*" = "status --json" ] || exit 90\n'
            '[ -z "${BAO_ADDR-}" ] || exit 91\n'
            'echo called >> "$0.calls"\n'
            "printf '%s\\n' '{\"MagicDNSSuffix\":\"tail.example\"}'\n")
        for tool in ("openssl", "tailscale"):
            (tools / tool).chmod(0o755)
        rs.PATH = f"{tools}:{rs.PATH}"

        def unpack(stream, dest, tops):
            scripts = Path(dest) / "scripts" / "openbao"
            scripts.mkdir(parents=True)
            for name in ("configure-staff.sh", "lib.sh"):
                shutil.copy2(Path(LIB).with_name(name), scripts / name)
            (scripts / "staff-jwt.json").write_text(json.dumps({
                "bound_issuer": "https://staff.example/realms/staff",
                "bound_audiences": ["openbao"], "client_id": "openbao-cli",
                "public_keys": {"test": {"public_key": public}},
            }))

        rs.unpack = unpack
        with self.patched(rs, work):
            self.assertEqual(po.main(["staff", SHA]), 1)
        address = tools / "openssl.addr"
        self.assertEqual(address.read_text(), "https://prod-forge-openbao.tail.example:8200")
        script = Path(work) / "src" / SHA / "scripts" / "openbao" / "configure-staff.sh"
        for args, override in (([], "https://127.0.0.1:28463"), (["--check"], None)):
            with self.subTest(args=args):
                env = {"PATH": rs.PATH, "HOME": work}
                if override is not None:
                    env["BAO_ADDR"] = override
                result = subprocess.run([str(script), *args], env=env,
                                        capture_output=True, timeout=5)
                self.assertEqual(result.returncode, 1)
                self.assertIn(b"staff approval is blocked", result.stderr)
                self.assertEqual(address.read_text(), override or "")
        self.assertEqual((tools / "tailscale.calls").read_text().splitlines(), ["called"])

    def test_a_file_without_sops_metadata_stays_root_only_and_fails_the_step(self):
        rs, work = self.fake_role_self(extra="printf 'seal_key_b64: plain\\n' > \"$PLATFORM_OPENBAO_OUT/plain.yaml\"\n")
        with self.patched(rs, work):
            self.assertEqual(po.main(["bootstrap", SHA]), 1)
        plain = os.path.join(work, "out", f"{SHA}-bootstrap", "plain.yaml")
        self.assertEqual(stat.S_IMODE(os.stat(plain).st_mode), 0o600)

    def test_publish_opens_an_earlier_output_without_fetching(self):
        work = tempfile.mkdtemp()
        sops = os.path.join(work, "out", f"{SHA}-bootstrap", "secrets", "openbao")
        os.makedirs(sops, 0o700)
        os.chmod(os.path.join(work, "out", f"{SHA}-bootstrap", "secrets"), 0o700)
        made = os.path.join(sops, "seal-key.sops.yaml")
        with open(made, "w") as f:
            f.write("seal_key_b64: ENC[x]\nsops:\n  age: []\n")
        os.chmod(made, 0o600)
        os.symlink("/etc/shadow", os.path.join(sops, "link.sops.yaml"))
        with mock.patch.object(po, "load_role_self", side_effect=AssertionError("fetched")), \
                mock.patch.object(po, "WORK", work), \
                mock.patch.object(po.os, "geteuid", return_value=0):
            # The symlink is refused, never followed.
            self.assertEqual(po.main(["publish", SHA]), 1)
            os.unlink(os.path.join(sops, "link.sops.yaml"))
            self.assertEqual(po.main(["publish", SHA]), 0)
            self.assertEqual(po.main(["publish", "b" * 40]), 1)
        self.assertEqual(stat.S_IMODE(os.stat(sops).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(sops)).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.stat(made).st_mode), 0o644)

    def test_open_pr_leaves_folders_the_operator_can_open(self):
        # lib.sh sets umask 077; install -D made the new folders 0700.
        out = tempfile.mkdtemp()
        sops = "secrets/tofu-state/prod-forge-openbao.sops.yaml"
        subprocess.run(["bash", "-c", '. "$1"; open_pr b t body "$2"', "_", LIB, sops], check=True,
                       env={**os.environ, "PLATFORM_OPENBAO_OUT": out}, stdout=subprocess.DEVNULL)
        for folder in ("secrets", "secrets/tofu-state"):
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(out, folder)).st_mode), 0o755, folder)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(out, sops)).st_mode), 0o644)

    # Helpers

    def fake_role_self(self, on_main_status="identical", extra=""):
        work = tempfile.mkdtemp()
        config = os.path.join(work, "runner.json")
        with open(config, "w") as f:
            json.dump({"repo": "arcforgelabs/platform"}, f)

        class Refused(Exception):
            pass

        def on_main(github, repo, token, sha):
            if on_main_status not in ("identical", "ahead"):
                raise Refused("not on main")

        def unpack(stream, dest, tops):
            os.makedirs(os.path.join(dest, "scripts", "openbao"), exist_ok=True)
            path = os.path.join(dest, "scripts", "openbao", "gateway-bootstrap.sh")
            with open(path, "w") as f:
                f.write(FAKE_BOOTSTRAP + extra)
            os.chmod(path, 0o755)

        tools = types.SimpleNamespace(
            installation_token=lambda perms: "t",
            github=lambda *a: {},
            tarball=lambda repo, token, sha: contextlib.nullcontext(None),
        )
        rs = types.SimpleNamespace(
            CONFIG=config, LIBEXEC="/nonexistent", PATH=os.environ["PATH"], Refused=Refused,
            load=lambda name, path: tools, on_main=on_main, unpack=unpack,
        )
        return rs, work

    @contextlib.contextmanager
    def patched(self, rs, work):
        with mock.patch.object(po, "load_role_self", return_value=rs), \
                mock.patch.object(po, "WORK", work), \
                mock.patch.object(po.os, "geteuid", return_value=0):
            yield


if __name__ == "__main__":
    unittest.main()
