#!/usr/bin/python3 -I
"""Offline tests for platform-key-window. No credentials, sudo or provider.

Gate: the wrapper takes one list of 1 to 8 different named key jobs and runs
only as root. It then becomes its own shelf's mint-token with exactly
--job-approval window <list>, so no other mint-token argument is open to Arc.
Only the process boundary (os.execve) is replaced.
"""
import contextlib
import importlib.machinery
import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import patch

FILES = Path(__file__).resolve().parents[1] / "files"
loader = importlib.machinery.SourceFileLoader("key_window", str(FILES / "platform-key-window"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)


class KeyWindow(unittest.TestCase):
    def run_main(self, argv, euid=0):
        err = io.StringIO()
        with patch.object(m.os, "geteuid", return_value=euid), patch.object(m.os, "execve") as execve, \
                contextlib.redirect_stderr(err):
            code = m.main(argv)
        return code, execve, err.getvalue()

    def test_a_listed_chain_becomes_mint_token_window_only(self):
        for entries in ("widgets-finish-mint", "clawrouter-rotate-admin-token,keycloak-host-key-scopes",
                        ",".join(["order-state-setup", "order-console-key-scopes", "keycloak-host-key-scopes",
                                  "widgets-setup", "widgets-finish-mint", "stack-keys-clawrouter-access",
                                  "stack-keys-clawrouter-router", "clawrouter-rotate-admin-token"])):
            with self.subTest(entries=entries):
                _, execve, _ = self.run_main([entries])
                run = [m.TOOLS + "/sbin/mint-token", "--job-approval", "window", entries]
                execve.assert_called_once_with(run[0], run, m.ENV)

    def test_other_input_and_non_root_never_start_mint_token(self):
        for argv in ([], ["widgets-setup", "widgets-setup"], ["widgets-setup,widgets-setup"], ["widgets-setup,"],
                     ["mint"], ["--list"], ["widgets-setup;id"], ["widgets-setup --minutes 600"],
                     [",".join(["widgets-setup"] * 9)], ["tofu-apply-console"], ["widgets-setup\n"]):
            with self.subTest(argv=argv):
                code, execve, err = self.run_main(argv)
                self.assertEqual(2, code)
                execve.assert_not_called()
                self.assertIn("platform-key-window: refused", err)
        code, execve, err = self.run_main(["widgets-setup"], euid=1000)
        self.assertEqual(2, code)
        execve.assert_not_called()
        self.assertIn("as root", err)

    def test_the_list_matches_the_mint_token_window_table(self):
        loader = importlib.machinery.SourceFileLoader(
            "mint_cf", str(Path(__file__).resolve().parents[4] / "scripts/cloudflare/mint-token"))
        mint = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(mint)
        self.assertEqual(sorted(mint.WINDOW_JOBS), sorted(m.ENTRY.strip("()").split("|")))


if __name__ == "__main__":
    unittest.main()
