#!/usr/bin/env python3
"""Haven private delivery (#1676): Arc's bot sends the approval, the output holds only the receipt.

Offline: a fake Bot API opener and a fake gateway pickup. No network, SSH or Telegram.
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
import urllib.error

ROOT = Path(__file__).resolve().parents[2]
TOKEN = "123456789:" + "A" * 35
AUDIENCE = "telegram:6838113018"
CODE = "WXYZ-ABCD"


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


client = load("client", ROOT / "scripts/gateway/operator-client.py")
deliver = load("deliver", ROOT / "scripts/gateway/arc-operator-deliver")


class Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class FakeBot:
    """Records each Bot API call; answers like Telegram."""
    def __init__(self, fail=None):
        self.calls, self.fail = [], fail

    def open(self, request, timeout=None):
        method = request.full_url.rsplit("/", 1)[1]
        self.calls.append((request.full_url, method, json.loads(request.data)))
        if self.fail:
            raise self.fail
        result = {"username": "arc_forge_bot"} if method == "getMe" else {"message_id": 77}
        return Reply(json.dumps({"ok": True, "result": result}).encode())


class Haven(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.openclaw = self.home / "openclaw.json"
        self.config = {"samuel_private_audience": AUDIENCE, "openclaw_config": str(self.openclaw),
                       "staff_issuer": client.STAFF_ISSUER}

    def write(self, path, text, mode=0o600):
        path.write_text(text)
        path.chmod(mode)
        return path

    def telegram(self, telegram, secrets=None):
        body = {"channels": {"telegram": telegram}}
        if secrets:
            body["secrets"] = {"providers": secrets}
        self.write(self.openclaw, json.dumps(body))


class TokenForms(Haven):
    def test_each_openclaw_form_gives_the_token_and_names_its_form(self):
        token_file = self.write(self.home / "bot-token", TOKEN + "\n")
        secrets = self.write(self.home / "secrets.json", json.dumps({"telegram": {"bot/token": TOKEN}}))
        single = self.write(self.home / "single", TOKEN + "\n")
        cases = [
            ({"tokenFile": str(token_file), "botToken": "1:wrong"}, None, {}, "tokenFile"),
            ({"botToken": TOKEN}, None, {}, "botToken"),
            ({"botToken": "${ARC_BOT}"}, None, {"ARC_BOT": TOKEN}, "botToken env"),
            ({"botToken": {"source": "env", "provider": "default", "id": "ARC_BOT"}}, None, {"ARC_BOT": TOKEN}, "botToken env ref"),
            ({"botToken": {"source": "file", "provider": "main", "id": "/telegram/bot~1token"}},
             {"main": {"source": "file", "path": str(secrets)}}, {}, "botToken file ref"),
            ({"botToken": {"source": "file", "provider": "one", "id": "value"}},
             {"one": {"source": "file", "path": str(single), "mode": "singleValue"}}, {}, "botToken file ref"),
            ({}, None, {"TELEGRAM_BOT_TOKEN": TOKEN}, "TELEGRAM_BOT_TOKEN"),
        ]
        for telegram, providers, environ, form in cases:
            with self.subTest(form=form, telegram=telegram):
                self.telegram(telegram, providers)
                self.assertEqual(client.telegram_token(self.config, environ), (TOKEN, form))

    def test_forms_not_read_here_and_unsafe_files_are_refused_without_the_value(self):
        self.telegram({"botToken": {"source": "exec", "provider": "vault", "id": "telegram#token"}})
        with self.assertRaisesRegex(client.Refused, "not read here; give the bot a tokenFile"):
            client.telegram_token(self.config, {})
        token_file = self.write(self.home / "bot-token", TOKEN, mode=0o666)
        self.telegram({"tokenFile": str(token_file)})
        with self.assertRaisesRegex(client.Refused, "unsafe file"):
            client.telegram_token(self.config, {})
        os.symlink(token_file, self.home / "link")
        self.telegram({"tokenFile": str(self.home / "link")})
        with self.assertRaisesRegex(client.Refused, "cannot open"):
            client.telegram_token(self.config, {})
        self.telegram({"botToken": "not-a-token"})
        with self.assertRaises(client.Refused) as refused:
            client.telegram_token(self.config, {})
        self.assertNotIn("not-a-token", str(refused.exception))
        self.write(self.openclaw, "{}", mode=0o666)
        with self.assertRaisesRegex(client.Refused, "unsafe file"):
            client.telegram_token(self.config, {})


class Sender(Haven):
    def setUp(self):
        super().setUp()
        self.telegram({"botToken": TOKEN})

    def test_send_goes_to_the_one_chat_and_returns_only_the_receipt(self):
        bot = FakeBot()
        send = client.telegram_sender(self.config, opener=bot)
        receipt = send(audience=AUDIENCE, message="Approve only if the page shows code " + CODE)
        self.assertEqual(receipt, {"accepted": True, "id": "telegram:6838113018:77"})
        url, method, body = bot.calls[0]
        self.assertEqual((url, method), ("https://api.telegram.org/bot" + TOKEN + "/sendMessage", "sendMessage"))
        self.assertEqual(body["chat_id"], 6838113018)
        self.assertTrue(body["protect_content"] and body["disable_web_page_preview"])
        self.assertNotIn(CODE, json.dumps(receipt))
        with self.assertRaisesRegex(client.Refused, "unverified private audience"):
            send(audience="telegram:12345678", message="x")
        with self.assertRaisesRegex(client.Refused, "unverified private audience"):
            client.telegram_sender({**self.config, "samuel_private_audience": "public:ci"}, opener=bot)
        self.assertEqual(len(bot.calls), 1)

    def test_a_failed_call_never_shows_the_address_that_holds_the_token(self):
        for fail in (urllib.error.HTTPError("https://api.telegram.org/bot" + TOKEN + "/sendMessage", 401, "no", {}, None),
                     urllib.error.URLError("https://api.telegram.org/bot" + TOKEN), OSError(TOKEN)):
            with self.subTest(fail=type(fail).__name__):
                send = client.telegram_sender(self.config, opener=FakeBot(fail))
                with self.assertRaises(client.Refused) as refused:
                    send(audience=AUDIENCE, message="m")
                self.assertNotIn(TOKEN, str(refused.exception))
                self.assertIsNone(refused.exception.__cause__)

    def test_check_names_the_bot_and_sends_nothing(self):
        bot = FakeBot()
        self.assertEqual(client.telegram_check(self.config, opener=bot),
                         {"telegram": "ok", "bot": "arc_forge_bot", "token_form": "botToken", "audience": AUDIENCE})
        self.assertEqual([call[1] for call in bot.calls], ["getMe"])


class FrontEnd(Haven):
    """arc-operator-deliver: the code goes to Telegram only, never to the output."""
    def setUp(self):
        super().setUp()
        self.telegram({"botToken": TOKEN})
        self.config_path = self.write(self.home / "arc-operator.json", json.dumps(self.config), mode=0o644)
        self.bot = FakeBot()
        self.sent_requests = []
        self.real = (client.request, client.read, client.telegram_sender, client.telegram_check)
        self.addCleanup(self.restore)
        bot = self.bot
        sender, check = client.telegram_sender, client.telegram_check
        client.telegram_sender = lambda config: sender(config, opener=bot)
        client.telegram_check = lambda config: check(config, opener=bot)
        client.request = self.request

    def restore(self):
        client.request, client.read, client.telegram_sender, client.telegram_check = self.real

    def request(self, command, config, data=None):
        self.sent_requests.append(command)
        issuer = client.STAFF_ISSUER
        pid = int(command.split()[-1])
        return json.dumps({"pid": pid, "request_path": "kv-admin/data/cloudflare/master", "user_code": CODE,
                           "verification_uri_complete": issuer + "/device?user_code=" + CODE}).encode()

    def run_main(self, argv, config_path=None):
        out = io.StringIO()
        status = deliver.main(argv, client=client, config_path=str(config_path or self.config_path), out=out,
                              sleep=lambda seconds: None)
        return status, out.getvalue()

    def test_pid_sends_the_link_privately_and_prints_only_the_receipt(self):
        status, out = self.run_main(["--pid", "4242", "--path", "kv-admin/data/cloudflare/master"])
        self.assertEqual(status, 0, out)
        self.assertEqual(json.loads(out), {"pid": 4242, "delivered": True, "receipt_id": "telegram:6838113018:77"})
        self.assertNotIn(CODE, out)
        self.assertNotIn("device", out)
        self.assertEqual(self.sent_requests, ["781 device-pickup 4242"])
        text = self.bot.calls[0][2]["text"]
        self.assertIn("Approve only if the page shows code " + CODE, text)
        self.assertIn("/device?user_code=" + CODE, text)

    def test_job_reads_the_window_output_for_its_process_and_list(self):
        output = ("mint-token: approval process 4242\n"
                  "mint-token: this one approval covers job 1 of 2: mint dns-edit\n"
                  "mint-token: this one approval covers job 2 of 2: revoke dns-edit\n")
        reads = iter([{"job": "j", "text": "", "next": 0, "more": False, "state": "running"},
                      {"job": "j", "text": output, "next": len(output), "more": False, "state": "running"}])
        client.read = lambda job, offset, config, sleep=None: next(reads)
        status, out = self.run_main(["--job", "20261123T030000Z-0123abcd", "--path", "kv-admin/data/cloudflare/master"])
        self.assertEqual((status, json.loads(out)["pid"]), (0, 4242))
        text = self.bot.calls[0][2]["text"]
        self.assertIn("This one approval covers: job 1 of 2: mint dns-edit; job 2 of 2: revoke dns-edit.", text)

    def test_a_job_with_no_approval_stops_before_any_pickup_or_send(self):
        client.read = lambda job, offset, config, sleep=None: {"job": job, "text": "done\n", "next": 5,
                                                               "more": False, "state": "done"}
        status, out = self.run_main(["--job", "20261123T030000Z-0123abcd", "--path", "kv-admin/data/cloudflare/master"])
        self.assertEqual((status, json.loads(out)), (2, {"refused": "the job output holds no approval process and step list"}))
        self.assertEqual((self.sent_requests, self.bot.calls), ([], []))

    def test_a_failed_send_says_reconcile_and_never_shows_the_code(self):
        self.bot.fail = OSError("down")
        status, out = self.run_main(["--pid", "4242", "--path", "kv-admin/data/cloudflare/master"])
        self.assertEqual(status, 2)
        self.assertEqual(json.loads(out), {"refused": "private delivery failed; outcome unconfirmed, reconcile"})
        self.assertNotIn(CODE, out)

    def test_check_and_argument_rules(self):
        status, out = self.run_main(["--check"])
        self.assertEqual((status, json.loads(out)["bot"]), (0, "arc_forge_bot"))
        for argv in (["--pid", "1"], ["--pid", "1", "--path", "kv-admin/data/other"], ["--check", "--pid", "1"]):
            with self.subTest(argv=argv), self.assertRaises(SystemExit), \
                    open(os.devnull, "w") as quiet, contextlib.redirect_stderr(quiet):
                self.run_main(argv)
        status, out = self.run_main(["--check"], config_path=self.home / "none.json")
        self.assertEqual((status, json.loads(out)), (2, {"refused": "cannot read none.json"}))


if __name__ == "__main__":
    unittest.main()
