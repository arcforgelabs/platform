"""No network calls or live Xero identities."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import xero_setup as setup

core = setup.core
CLIENT = "A" * 32
EMAIL = "owner@example.test"
CALLBACK = "https://example.test/xero/oauth/callback"


class OperatorSetup(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        root = Path(temp)
        self.enterContext(patch.dict(core.os.environ, {"XERO_TOKEN_STORE_MODE": "encrypted"}, clear=True))
        self.store = core.TokenStore(root / "tokens.json")
        self.emails = root / "emails.txt"
        self.app = root / "app.json"
        self.events = []
        self.input = self.enterContext(patch.object(sys, "stdin"))
        self.input.readline.side_effect = lambda: self.events[-1]["confirmation"]
        self.response = {"scope": setup.SCOPES, "access_token": "example-access", "refresh_token": "example-refresh",
                         "expires_in": 1800, "id_token": "example-id"}
        self.enterContext(patch.multiple(core, DEFAULT_PUBLIC_OAUTH_APP_PATH=self.app,
                                        DEFAULT_APPROVED_EMAILS_PATH=self.emails, DEFAULT_OAUTH_PENDING_DIR=root / "pending"))
        self.enterContext(patch.object(setup, "emit", lambda **data: self.events.append(data)))
        self.enterContext(patch.object(core, "wait_for_callback", side_effect=lambda *a, **kw: {"state": kw["state"], "code": "example-code"}))
        self.exchange = self.enterContext(patch.object(core, "exchange_authorization_code", return_value=self.response))
        self.identity = self.enterContext(patch.object(core, "decode_xero_id_token_claims", return_value={"email": EMAIL}))
        self.connections = self.enterContext(patch.object(core, "fetch_connections", return_value=[{"tenantId": "org"}]))
        self.get = self.enterContext(patch.object(core, "http_get_json", return_value={"Organisations": [{"OrganisationID": "org", "Name": "Example"}]}))

    def connect(self):
        setup.connect(self.store, CLIENT, EMAIL, CALLBACK)

    def test_connect(self):
        self.connect()
        url = urlsplit(self.events[0]["url"])
        query = parse_qs(url.query)
        self.assertEqual(url.hostname, "login.xero.com")
        self.assertEqual(query["redirect_uri"], [CALLBACK])
        self.assertNotIn("reports", query["scope"][0])
        self.assertNotIn("attachments", query["scope"][0])
        self.assertEqual(query["code_challenge"], [core.create_code_challenge(self.exchange.call_args.kwargs["code_verifier"])])
        self.assertTrue(all(v.endswith(".read") for v in query["scope"][0].split() if v.startswith("accounting.")))
        self.assertEqual(self.emails.read_text().strip(), EMAIL)
        self.assertEqual(self.store.load()["active_tenant_id"], "org")
        self.assertTrue(self.store.describe()["encrypted"])
        self.assertEqual(self.events[-1], {"state": "ready", "organisation": "Example"})
        self.assertNotIn("example-access", json.dumps(self.events))
        self.assertNotIn("example-refresh", self.store.path.read_text())
        with self.assertRaisesRegex(setup.SetupError, "existing"):
            self.connect()

    def test_missing_scope_uses_verified_claim(self):
        def encode(value):
            return core.b64url(json.dumps(value).encode())
        self.response.pop("scope")
        header = encode({"alg": "RS256", "kid": "demo"})
        body = encode({"iss": core.XERO_OIDC_ISSUER, "scope": setup.SCOPES.split()})
        self.response["access_token"] = f"{header}.{body}.example"
        with patch.object(core, "_verify_xero_id_token_signature") as verify:
            self.connect()
            verify.assert_called_once()
        self.assertEqual(set(self.store.load()["scope"].split()), set(setup.SCOPES.split()))

    def test_broader_cli_grant_stays_separate(self):
        import io
        self.store.save(dict(self.response, scope=setup.SCOPES + " accounting.invoices"))
        with patch.object(setup.os, "umask"), patch.object(core, "token_store_path", return_value=self.store.path), patch.object(
            setup.sys, "stdin", io.StringIO('{"action":"check"}')
        ), patch.object(core.xero_single_connection, "assert_single_connection"):
            setup.main()
        self.assertEqual(self.events, [{"state": "existing"}])
        self.get.assert_not_called()

    def test_optional_reads(self):
        self.response["scope"] += " " + setup.REPORTS + " " + setup.ATTACHMENTS
        setup.connect(self.store, CLIENT, EMAIL, CALLBACK, reports=True, attachments=True)
        self.assertEqual(set(parse_qs(urlsplit(self.events[0]["url"]).query)["scope"][0].split()), set(self.response["scope"].split()))

    def test_allowlist(self):
        self.emails.write_text("another@example.test\n")
        with self.assertRaisesRegex(setup.SetupError, "email"):
            self.connect()
        self.exchange.assert_not_called()
        self.assertFalse(self.store.path.exists())

    def test_reject_before_persistence(self):
        for target, value, reason in [
            (self.identity, {"email": "other@example.test"}, "email"),
            (self.connections, [{"tenantId": "a"}, {"tenantId": "b"}], "one"),
            (self.exchange, dict(self.response, scope=setup.SCOPES + " accounting.invoices"), "scope"),
            (self.get, {"Organisations": []}, "organisation"),
        ]:
            before = target.return_value
            target.return_value = value
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(setup.SetupError, reason):
                    self.connect()
                self.assertFalse(self.store.path.exists() or self.app.exists() or self.emails.exists())

            target.return_value = before

    def test_failed_save_only_rolls_back_new_metadata(self):
        with patch.object(core.TokenStore, "save", side_effect=OSError("storage failure")):
            with self.assertRaises(OSError):
                self.connect()
            self.assertFalse(self.app.exists() or self.emails.exists())
            self.emails.write_text(EMAIL + "\n")
            with self.assertRaises(OSError):
                self.connect()
            self.assertFalse(self.app.exists())
            self.assertEqual(self.emails.read_text(), EMAIL + "\n")

    def test_organisation_must_be_confirmed_before_first_save(self):
        self.input.readline.side_effect = lambda: "old"
        with self.assertRaisesRegex(setup.SetupError, "denied"):
            self.connect()
        self.assertEqual(self.events[-1]["organisation"], "Example")
        self.assertFalse(self.store.path.exists() or self.emails.exists() or self.app.exists())

    def test_cancelled(self):
        with patch.object(core, "wait_for_callback", return_value={"state": "wrong", "code": "ignored"}):
            with self.assertRaisesRegex(setup.SetupError, "denied"):
                self.connect()
        self.exchange.assert_not_called()
        self.assertEqual(list(core.oauth_pending_dir().iterdir()), [])
