"""Short-lived browser-only check. No order, session, journal or signing calls."""
import secrets
import time
from threading import Lock

from flask import Flask, request, redirect, make_response

from .review import ACS, ENTITY, GROUP, ORIGIN, hex64, require

COOKIE = "__Host-login-check"


def create(provider, subject, end):
    require(hex64(subject) and time.time() < end <= time.time() + 900)
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 200000
    pending = {}
    lock = Lock()

    @app.before_request
    def validate():
        require(request.host == ORIGIN[8:] and not request.args and time.time() < end)

    @app.errorhandler(Exception)
    def refused(_):
        return "Sign-in check unavailable.", 409

    @app.after_request
    def protect(response):
        response.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "same-origin",
            "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; form-action 'self' https://arcforgelabs.cloudflareaccess.com https://accounts.google.com; base-uri 'none'",
            "X-Content-Type-Options": "nosniff"})
        return response

    @app.get("/check")
    def page():
        return ('<h1>Check deployment sign-in</h1><p>This cannot approve a deployment.</p>'
                '<form method="post"><button>Check my sign-in</button></form>')

    @app.post("/check")
    def begin():
        require(request.headers.get("Origin") == ORIGIN)
        browser, challenge = secrets.token_hex(32), "_" + secrets.token_hex(32)
        with lock:
            for key, (_, until) in list(pending.items()):
                if until <= time.time():
                    del pending[key]
            require(len(pending) < 32)
            pending[browser] = challenge, min(end, time.time() + 180)
        response = redirect(provider.redirect(challenge), code=303)
        response.set_cookie(COOKIE, browser, max_age=180, secure=True, httponly=True, samesite="None", path="/")
        return response

    @app.post("/saml/acs")
    def callback():
        cookies = request.cookies.getlist(COOKIE)
        require(len(cookies) == 1 and hex64(cookies[0]))
        with lock:
            challenge, until = pending.pop(cookies[0])
        require(time.time() < until and request.mimetype == "application/x-www-form-urlencoded"
                and set(request.form) == {"SAMLResponse"} and len(request.form.getlist("SAMLResponse")) == 1)
        identity = provider.verify(request.form["SAMLResponse"], challenge, ACS, ENTITY)
        require(identity.request == challenge and identity.subject == subject and identity.groups == (GROUP,)
                and time.time() < min(identity.until, until))
        response = make_response("Signed login and group verified. No deployment approved.")
        response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="None", path="/")
        return response
    return app
