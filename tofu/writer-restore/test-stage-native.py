"""No credentials, network, provider or plan output. Local encrypted fixture only."""
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import stage_native as native


class Local(native.Reader):
    # Only for the isolated fixture below. No root paths or installed issuer.
    def check(self):
        native.require(self.owner.current(self.source, self.bundle, self.binding, self.plan) is True)


class Native(unittest.TestCase):
    def test_no_unsealed_or_plaintext_input(self):
        fd = os.memfd_create("synthetic", os.MFD_ALLOW_SEALING)
        self.addCleanup(os.close, fd)
        os.write(fd, b"{}")
        with self.assertRaises(RuntimeError):
            native.sealed(fd)
        fcntl.fcntl(fd, fcntl.F_ADD_SEALS, native.SEALS)
        with self.assertRaises(RuntimeError):
            native.sealed(fd)

    def test_no_implicit_installation(self):
        with self.assertRaises(RuntimeError), native.review("a"*40):
            self.fail("unexpected review")

    def test_encrypted_local_fixture(self):
        self.assertNotEqual(os.geteuid(), 0)
        root = Path(__file__).resolve().parent
        owner = Mock(bundle="b"*64, core="/usr/bin/tofu")
        owner.current.return_value = owner.bind.return_value = owner.matches.return_value = True
        ticket = dict(issued=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                      digest=owner.bundle, key_id="public-test-name", signature="c"*64,
                      session_token="public-test-marker")
        env = dict(TF_VAR_linode_token="PUBLIC_TEST_ONLY_LINODE_INPUT",
                   TF_VAR_state_passphrase="PUBLIC_TEST_ONLY_ENCRYPTION_FIXTURE_2059")
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"HOME": temp}))
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp)
        block = (root / "versions.tf").read_text().split("  encryption {")[1].split('provider "linode"')[0]
        config = 'terraform {\n  encryption {' + block + (root / "variables.tf").read_text()
        self.assertNotIn('provider "', config.replace('key_provider "', 'key "'))
        self.assertNotIn('backend "', config)
        Path("main.tf").write_text(config + '\noutput "fixture" { value = "public" }\n')
        fd = os.memfd_create("synthetic", os.MFD_ALLOW_SEALING)
        self.addCleanup(os.close, fd)
        reader = Local(owner, "a"*40, Mock(nonce="d"*64), ticket, env, fd)
        reader.prepare()
        owner.bind.assert_called_once_with(reader.binding, native.digest(reader.saved), fd)
        with self.assertRaises(OSError):
            os.pwrite(fd, b"x", 0)
        raw = reader.show(reader.saved)
        doc = json.loads(raw)
        self.assertEqual(doc["terraform_version"], "1.13.1")
        self.assertEqual(doc["variables"], dict(boot_ticket=dict(value=ticket)))
        for name in ("state_passphrase", "linode_token"):
            self.assertIs(doc["configuration"]["root_module"]["variables"][name]["ephemeral"], True)
            self.assertNotIn(env["TF_VAR_"+name].encode(), raw)
        with self.assertRaises(RuntimeError):
            reader.show(reader.saved + b"x")
        with self.assertRaises(RuntimeError):
            reader.prepare()
        owner.current.return_value = False
        with self.assertRaises(RuntimeError):
            reader.show(reader.saved)


if __name__ == "__main__":
    unittest.main()
