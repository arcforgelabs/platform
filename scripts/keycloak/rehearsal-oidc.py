"""Check a synthetic OIDC browser session across a hosted Keycloak outage."""

import base64
import hashlib
import io
import json
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, Request, build_opener
from urllib.response import addinfourl


CLIENT = "fixture-browser"
USER = "fixture-user"


class CheckFailed(RuntimeError):
    pass


def decode_url64(segment):
    return base64.b64decode(segment + "=" * (-len(segment) % 4), altchars=b"-_", validate=True)


def der(tag, data):
    length = len(data)
    if length < 128:
        return bytes((tag, length)) + data
    encoded_length = length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes((tag, 128 + len(encoded_length))) + encoded_length + data


def rsa_public_key(jwk):
    def integer(field):
        raw = decode_url64(jwk[field]).lstrip(b"\0")
        return der(2, (b"\0" if not raw or raw[0] & 128 else b"") + raw)

    return der(48, integer("n") + integer("e"))


def claims(token, keys):
    header, payload, signature = token.split(".")
    params = json.loads(decode_url64(header))
    matches = [key for key in keys if key.get("kid") == params.get("kid") and key.get("kty") == "RSA"
               and key.get("use", "sig") == "sig" and key.get("alg", "RS256") == "RS256"]
    if params.get("alg") != "RS256" or len(matches) != 1:
        raise CheckFailed("the ID token did not use a unique RS256 signing key")
    with tempfile.TemporaryDirectory(prefix="rehearsal-verify-") as directory:
        key = Path(directory) / "public.der"
        sig = Path(directory) / "signature"
        key.write_bytes(rsa_public_key(matches[0]))
        sig.write_bytes(decode_url64(signature))
        verified = subprocess.run(["/usr/bin/openssl", "dgst", "-sha256", "-keyform", "DER", "-verify", str(key),
                                   "-signature", str(sig)], input=f"{header}.{payload}".encode(),
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    if verified.returncode:
        raise CheckFailed("the ID token signature did not verify against the realm JWKS")
    return json.loads(decode_url64(payload))


class LoginForm(HTMLParser):
    action = None

    def handle_starttag(self, tag, attributes):
        fields = dict(attributes)
        if tag == "form" and fields.get("id") == "kc-form-login":
            self.action = fields.get("action")


class SameIssuerRedirect(HTTPRedirectHandler):
    def __init__(self, issuer, callback):
        self.issuer = issuer
        self.callback = callback

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith(f"{self.issuer}/"):
            raise CheckFailed("redirect left the rehearsal issuer")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

    def http_error_302(self, req, fp, code, msg, headers):
        destination = urljoin(req.full_url, headers.get("Location", ""))
        if destination.startswith(f"{self.callback}?"):
            fp.close()
            return addinfourl(io.BytesIO(), headers, destination, code)
        return super().http_error_302(req, fp, code, msg, headers)

    http_error_303 = http_error_302


class Probe:
    def __init__(self, issuer):
        self.issuer = issuer
        self.callback = f"{issuer}/fixture-callback"
        self.browser = self.new_browser()

    def new_browser(self):
        return build_opener(HTTPCookieProcessor(CookieJar()), SameIssuerRedirect(self.issuer, self.callback))

    def request(self, browser, url, fields=None, access_token=None):
        if not url.startswith(f"{self.issuer}/"):
            raise CheckFailed("request left the rehearsal issuer")
        headers = {"Cache-Control": "no-cache, no-store"}
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        body = urlencode(fields).encode() if fields is not None else None
        return browser.open(Request(url, body, headers), timeout=12)

    def assure_id_token(self, token, nonce):
        identity = claims(token, self.keys["keys"])
        audience = identity.get("aud")
        expected_audience = audience == CLIENT or (isinstance(audience, list) and CLIENT in audience)
        if (identity.get("iss") != self.issuer or not expected_audience or identity.get("azp", CLIENT) != CLIENT
                or identity.get("nonce") != nonce or not identity.get("sub")
                or type(identity.get("exp")) is not int or identity["exp"] <= time.time()):
            raise CheckFailed("the ID token claims did not match the requested browser session")
        return identity["sub"]

    def json(self, browser, path, fields=None):
        with self.request(browser, f"{self.issuer}/{path}", fields) as response:
            return json.load(response), response.headers.get("X-Rehearsal-Node")

    def sign_in(self, browser, expected_node, password=None):
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        state = secrets.token_urlsafe(20)
        nonce = secrets.token_urlsafe(20)
        request = {"client_id": CLIENT, "response_type": "code", "scope": "openid",
                   "redirect_uri": self.callback, "state": state, "nonce": nonce, "code_challenge_method": "S256",
                   "code_challenge": challenge}
        if password is None:
            request["prompt"] = "none"
        with self.request(browser, f"{self.issuer}/protocol/openid-connect/auth?{urlencode(request)}") as page:
            landing = page.url
            if password is not None:
                form = LoginForm()
                form.feed(page.read().decode())
                if not form.action or page.headers.get("X-Rehearsal-Node") != expected_node:
                    raise CheckFailed("login form was missing or came from the wrong node")
                action = urljoin(landing, form.action)
                if not action.startswith(f"{self.issuer}/login-actions/"):
                    raise CheckFailed("login form action left the synthetic realm")
        if password is not None:
            with self.request(browser, action, {"username": USER, "password": password}) as page:
                landing = page.url
        parameters = parse_qs(urlsplit(landing).query)
        if (not landing.startswith(f"{self.callback}?") or parameters.get("state") != [state]
                or "error" in parameters or len(parameters.get("code", [])) != 1):
            raise CheckFailed("browser sign-in did not return the matching authorization code")
        tokens, served_by = self.json(browser, "protocol/openid-connect/token", {
            "grant_type": "authorization_code", "client_id": CLIENT, "redirect_uri": self.callback,
            "code": parameters["code"][0], "code_verifier": verifier,
        })
        if served_by != expected_node or not all(tokens.get(key) for key in (
                "access_token", "refresh_token", "session_state", "id_token")):
            raise CheckFailed("authorization-code exchange returned no session on the expected node")
        tokens["verified_subject"] = self.assure_id_token(tokens["id_token"], nonce)
        return tokens

    def discover(self, node):
        data, actual = self.json(self.browser, ".well-known/openid-configuration")
        if data.get("issuer") != self.issuer:
            raise CheckFailed("the advertised issuer changed")
        return actual == node

    def before_outage(self, password):
        self.keys, signer = self.json(self.browser, "protocol/openid-connect/certs")
        if signer != "a" or not self.keys.get("keys"):
            raise CheckFailed("node A did not serve signing keys")
        self.session = self.sign_in(self.browser, "a", password)

    def after_outage(self, password, stopped_at):
        wait(lambda: self.discover("b"), "discovery on node B", 100)
        discovery_elapsed = time.monotonic() - stopped_at
        keys, signer = self.json(self.browser, "protocol/openid-connect/certs")
        if signer != "b" or keys != self.keys:
            raise CheckFailed("signing keys changed during the outage")
        refreshed, server = self.json(self.browser, "protocol/openid-connect/token", {
            "grant_type": "refresh_token", "client_id": CLIENT, "refresh_token": self.session["refresh_token"],
        })
        session_id = self.session["session_state"]
        if server != "b" or refreshed.get("session_state") != session_id or not refreshed.get("access_token"):
            raise CheckFailed("the pre-outage session did not refresh through node B")
        with self.request(self.browser, f"{self.issuer}/protocol/openid-connect/userinfo",
                          access_token=refreshed["access_token"]) as response:
            if response.headers.get("X-Rehearsal-Node") != "b" or json.load(response).get("sub") != self.session["verified_subject"]:
                raise CheckFailed("the refreshed access token did not identify the original user through node B")
        refresh_elapsed = time.monotonic() - stopped_at
        if self.sign_in(self.browser, "b")["session_state"] != session_id:
            raise CheckFailed("silent SSO did not retain the original browser session")
        silent_elapsed = time.monotonic() - stopped_at
        if self.sign_in(self.new_browser(), "b", password)["session_state"] == session_id:
            raise CheckFailed("a fresh browser received the old session ID")
        return {"discovery_s": round(discovery_elapsed, 2), "refresh_s": round(refresh_elapsed, 2),
                "silent_sso_s": round(silent_elapsed, 2), "fresh_login_s": round(time.monotonic() - stopped_at, 2)}


def wait(check, purpose, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if check():
                return
        except HTTPError as error:
            if error.code != 404 and error.code < 500:
                raise
        except (TimeoutError, URLError):
            pass
        time.sleep(1)
    raise CheckFailed(f"timed out waiting for {purpose}")


def realm(password, callback):
    return {"realm": "rehearsal", "enabled": True, "sslRequired": "external", "registrationAllowed": False,
            "clients": [{"clientId": CLIENT, "protocol": "openid-connect", "enabled": True,
                         "publicClient": True, "standardFlowEnabled": True, "directAccessGrantsEnabled": False,
                         "redirectUris": [callback], "attributes": {"pkce.code.challenge.method": "S256"}}],
            "users": [{"username": USER, "enabled": True, "firstName": "Test", "lastName": "User",
                       "email": "fixture@example.invalid", "emailVerified": True,
                       "credentials": [{"type": "password", "value": password, "temporary": False}]}]}
