import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from render_units import units


CONTAINER = "a" * 64
PAIRING = "12345678-1234-4321-8888-123456789abc"
NAME = "arcforge-local-" + PAIRING
ARGS = (CONTAINER, "c7k2mq", PAIRING, "/home/agent")


class LocalAgent(unittest.TestCase):
    def test_one_enrollment_no_pair_or_access_mutation(self):
        files = units(*ARGS)
        commands = {
            line for text in files.values() for line in text.splitlines()
            if line.startswith("Exec")
        }
        self.assertEqual(commands, {
            f"ExecStart=/usr/bin/podman start --attach {CONTAINER}",
            f"ExecStop=/usr/bin/podman stop --time 20 {CONTAINER}",
            f"ExecStart=/usr/bin/podman exec {CONTAINER} /runtime/cloudflared "
            "tunnel --no-autoupdate --protocol quic run --token-file "
            "/home/agent/.arcforge-local/delivery/token",
            f"ExecStart=/usr/bin/podman exec {CONTAINER} node "
            f"/runtime/arcforge-local-ready.mjs c7k2mq {PAIRING} "
            "/home/agent/.arcforge-local/delivery/report.json",
        })

    def test_rejects_ambiguous_targets_and_unit_injection(self):
        for index, bad in enumerate(("latest", "acct\n", PAIRING.upper(),
                                     "/home/../other", "connector%u")):
            args = [*ARGS, "cloudflared"]
            args[index] = bad
            with self.subTest(index=index), self.assertRaises(ValueError):
                units(*args)

    def test_two_rootless_gateways_keep_distinct_connections(self):
        sibling = "456789ab-1234-4123-8888-123456789abc"
        first = units(*ARGS, docker_socket="/home/agent/scout/docker.sock")
        other = units("b" * 64, ARGS[1], sibling, ARGS[3],
                      docker_socket="/home/agent/luna/docker.sock")
        self.assertTrue(set(first).isdisjoint(other))
        for files, cid, pairing, slot, excluded in (
            (first, CONTAINER, PAIRING, "scout", "luna"),
            (other, "b" * 64, sibling, "luna", "scout"),
        ):
            name = "arcforge-local-" + pairing
            output = "".join(files.values())
            self.assertNotIn(excluded, output)
            self.assertNotIn("podman", output)
            self.assertIn("WantedBy=default.target", files[name + ".target"])
            engine = f"/usr/bin/docker --host unix:///home/agent/{slot}/docker.sock"
            commands = [line for line in output.splitlines() if line.startswith("Exec")]
            self.assertEqual(len(commands), 4)
            for command in commands:
                self.assertIn(engine + " ", command)
                self.assertIn(cid, command)
            self.assertIn(f"{engine} start --attach {cid}", output)
            self.assertIn(f"{engine} stop --time 20 {cid}", output)
            self.assertIn(f"{engine} exec {cid} /runtime/cloudflared", output)
            self.assertIn(f"arcforge-local-ready.mjs {ARGS[1]} {pairing} ", output)

    def test_wsl_private_data_directory(self):
        root = "/home/agent-trial/.local/share/arc-host-test"
        files = units(*ARGS[:3], root + "/gateway", docker_socket=root + "/docker.sock")
        self.assertIn("unix://" + root + "/docker.sock", files[NAME + "-gateway.service"])
        self.assertIn(root + "/gateway/.arcforge-local/delivery/token", files[NAME + "-tunnel.service"])
        for bad in (root + "/..", root + "/.other", "/home/agent/.local/elsewhere"):
            with self.assertRaises(ValueError):
                units(*ARGS[:3], bad)
            with self.assertRaises(ValueError):
                units(*ARGS, docker_socket=bad + "/docker.sock")

    def test_standard_per_user_socket(self):
        files = units(*ARGS, docker_socket="/run/user/1000/docker.sock")
        self.assertIn("--host unix:///run/user/1000/docker.sock",
                      files[NAME + "-gateway.service"])

    def test_no_implicit_or_shared_docker_socket(self):
        for path in ("", "/run/docker.sock", "/var/run/docker.sock",
                     "tcp://example.test", "/home/agent/../docker.sock",
                     "/home/agent/x%u/docker.sock", "/run/user/0/slot/docker.sock",
                     "/home/agent/x/docker.sock\nExecStart=/bin/false"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                units(*ARGS, docker_socket=path)

    @unittest.skipUnless(shutil.which("systemd-analyze") and Path("/usr/bin/podman").exists(),
                         "requires systemd and Podman")
    def test_systemd_accepts_target_and_siblings(self):
        with tempfile.TemporaryDirectory() as directory:
            for name, text in units(*ARGS).items():
                (Path(directory) / name).write_text(text, encoding="utf-8")
            subprocess.run(["systemd-analyze", "verify", "--recursive-errors=yes",
                            str(Path(directory) / (NAME + ".target"))], check=True)
