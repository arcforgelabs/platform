"""Installed Cloud Run entrypoint. Both URLs are pinned at release time."""
import base64
import os
import re

from google.auth import default, impersonated_credentials
from google.auth.transport.requests import Request
from google.oauth2 import id_token
import requests
from flask import Flask

from . import browser, http_owner, storage
from .cloudflare_saml import Cloudflare, fingerprint
from .workspace_membership import current_subject, SCOPE
from .review import Owner, ORIGIN, require


def build():
    env = os.environ
    audience = ORIGIN.replace("https://deploy-review-", "https://deploy-approval-owner-")
    if env.get("ACTIVATION") == "held":
        require(env["SERVICE_ROLE"] in ("browser", "owner"))
        app = Flask(__name__, static_folder=None)

        @app.get("/ready")
        def readiness():
            return dict(role=env["SERVICE_ROLE"], activation="held", revision=env["K_REVISION"])
        return app

    if env.get("ACTIVATION") == "login-check":
        from .qualification import create
        require(env["SERVICE_ROLE"] == "browser")
        provider = Cloudflare(env["ACCESS_AUDIENCE"], env["ACCESS_CERTIFICATE"])
        return create(provider, env["CHECK_SUBJECT"], int(env["CHECK_UNTIL"]))
    require(env.get("ACTIVATION") == "active")
    provider = Cloudflare(env["ACCESS_AUDIENCE"], env["ACCESS_CERTIFICATE"])
    if env["SERVICE_ROLE"] == "browser":
        def post(route, body):
            require(route in ("begin", "callback", "decision"))
            bearer = "Bearer " + id_token.fetch_id_token(Request(), audience)
            r = requests.post(audience + "/" + route, json=body, timeout=(3, 12),
                              allow_redirects=False, headers={"Authorization": bearer,
                              "X-Serverless-Authorization": bearer})
            require(r.status_code == 200)
            return r.json()
        return browser.create(post, provider)

    require(env["SERVICE_ROLE"] == "owner" and not env.get("FIRESTORE_EMULATOR_HOST"))
    front, controller = env["FRONT_ID"], env["CONTROLLER_ID"]
    require(all(re.fullmatch("[0-9]{10,32}", v) for v in (front, controller)))

    def caller(header):
        require(header and header.startswith("Bearer ") and len(header) < 8192)
        claims = id_token.verify_oauth2_token(header[7:], Request(), audience=audience)
        return claims["sub"]

    email, user, group = env["APPROVER_EMAIL"], env["APPROVER_ID"], env["GROUP_ID"]
    source, _ = default(scopes=["https://www.googleapis.com/auth/cloud-platform"])

    def token(scope):
        require(scope == SCOPE)
        reader = "deploy-review-reader@" + storage.PROJECT + ".iam.gserviceaccount.com"
        creds = impersonated_credentials.Credentials(source_credentials=source,
                target_principal=reader, target_scopes=[SCOPE], lifetime=300)
        creds.refresh(Request())
        return creds.token

    def member():
        return current_subject(provider.issuer, group, email, user, token)

    public = base64.b64decode(env["RECEIPT_PUBLIC"], validate=True)
    owner = Owner(storage.transactions(), member, fingerprint(provider.issuer, email),
                  storage.signer(public, env["KEY_VERSION"]), public, provider.verify,
                  base64.b64decode(env["OBSERVER_PUBLIC"], validate=True))
    return http_owner.create(owner, caller, front, controller)
