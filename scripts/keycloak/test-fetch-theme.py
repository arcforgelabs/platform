#!/usr/bin/env python3
"""Offline test for fetch-theme.py: the pin checks, the token only on the API
host, the redirect host and the SHA-256 check. No network.

    python3 scripts/keycloak/test-fetch-theme.py
"""
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import unittest
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("fetch_theme", os.path.join(HERE, "fetch-theme.py"))
_spec = importlib.util.spec_from_loader(_loader.name, _loader)
ft = importlib.util.module_from_spec(_spec)
_loader.exec_module(ft)

JAR = b"PK\x03\x04 a theme jar"
SHA = hashlib.sha256(JAR).hexdigest()
REPO, TAG, NAME = "arcforgelabs/platform", "accounts-theme-v0.4.0", "arcforge-keycloak-theme-0.4.0.jar"
GOOD = "https://release-assets.githubusercontent.com/github-production-release-asset/1/2?sig=x"


class Opener:
    """Answers like GitHub; records each request's URL and Authorization."""

    def __init__(self, location=GOOD, body=JAR, assets=None):
        self.location, self.body, self.seen = location, body, []
        self.assets = assets if assets is not None else [{"name": NAME, "id": 7}, {"name": NAME + ".sha256", "id": 8}]

    def open(self, request, timeout=None):
        url = request.full_url
        self.seen.append((url, request.get_header("Authorization")))
        if url == f"{ft.API}/repos/{REPO}/releases/tags/{TAG}":
            return io.BytesIO(json.dumps({"assets": self.assets}).encode())
        if url == f"{ft.API}/repos/{REPO}/releases/assets/7":
            raise urllib.error.HTTPError(url, 302, "Found", {"Location": self.location}, None)
        if url == self.location:
            return io.BytesIO(self.body)
        raise AssertionError(f"unexpected request {url}")


class FetchTheme(unittest.TestCase):
    def test_pin_names_the_release_and_the_asset(self):
        self.assertEqual(ft.pin({"keycloak_theme_repo": REPO, "keycloak_theme_version": "0.4.0", "keycloak_theme_sha256": SHA}),
                         (REPO, TAG, NAME, SHA))

    def test_pin_refuses_an_empty_or_bad_value(self):
        for bad in ({"keycloak_theme_sha256": ""}, {"keycloak_theme_version": "v0.4.0"}, {"keycloak_theme_repo": "platform"}):
            with self.subTest(bad=bad), self.assertRaises(ft.Refused):
                ft.pin({"keycloak_theme_repo": REPO, "keycloak_theme_version": "0.4.0", "keycloak_theme_sha256": SHA, **bad})

    def test_token_goes_only_to_the_api_and_the_jar_matches(self):
        opener = Opener()
        self.assertEqual(ft.fetch(opener, REPO, TAG, NAME, SHA, "TOKEN"), JAR)
        for url, auth in opener.seen:
            self.assertEqual(auth is not None, url.startswith(ft.API + "/"), url)

    def test_a_redirect_to_another_host_is_refused(self):
        for location in ("https://evil.example/x", "http://release-assets.githubusercontent.com/x"):
            with self.subTest(location=location), self.assertRaises(ft.Refused):
                ft.fetch(Opener(location=location), REPO, TAG, NAME, SHA, "TOKEN")

    def test_a_jar_that_does_not_match_the_pin_is_refused(self):
        with self.assertRaisesRegex(ft.Refused, "not the pinned"):
            ft.fetch(Opener(body=b"other"), REPO, TAG, NAME, SHA, "TOKEN")

    def test_a_release_without_the_asset_is_refused(self):
        with self.assertRaisesRegex(ft.Refused, "no single asset"):
            ft.fetch(Opener(assets=[]), REPO, TAG, NAME, SHA, "TOKEN")


if __name__ == "__main__":
    unittest.main()
