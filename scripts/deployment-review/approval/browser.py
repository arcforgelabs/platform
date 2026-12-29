"""Only this frontend accepts browser traffic. It has no storage or signing grants."""
import secrets
from flask import Flask, redirect, request, render_template_string, make_response
from .review import ORIGIN, require, hex64

COOKIE = "__Host-deploy"
PAGE = """<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width, initial-scale=1">
<title>Review deployment</title>
<style>body{font:18px/1.5 system-ui;margin:5vh auto;padding:0 20px;max-width:42em}
pre,dd{white-space:pre-wrap;overflow-wrap:anywhere;margin:0 0 1em}
button{font:inherit;padding:.7em 1em;margin:.3em;border-radius:.4em}
button[value=approve]{color:white;background:#114c3a}</style>
<h1>Review deployment</h1>
<p>{{ order.job.target }} · #{{ order.job.issue }} · attempt {{ order.job.attempt }}</p>
<pre>{{ order.summary }}</pre>
<dl>{% for key,value in order.job.items() %}<dt><strong>{{ key }}</strong></dt>
<dd>{{ value }}</dd>{% endfor %}</dl>
<p>Decision expires at {{ expiry }} UTC.</p>
<form method=post action=/decision>
<input type=hidden name="csrf" value="{{ csrf }}">
<button name=choice value=cancel>Cancel</button>
<button name=choice value=approve>Approve this deployment</button></form></html>"""


def create(post, provider):
    from datetime import datetime, timezone
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=200000)

    @app.after_request
    def protect(response):
        response.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "same-origin" if request.path == "/saml/acs" else "no-referrer",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'",
            "X-Content-Type-Options": "nosniff"})
        return response

    @app.errorhandler(Exception)
    def held(_):
        return "Review unavailable. Check the original job before continuing.", 409

    @app.before_request
    def origin():
        require(request.host == ORIGIN[8:] and not request.args)

    @app.get("/review/<binding>")
    def open_review(binding):
        require(hex64(binding))
        browser = secrets.token_hex(32)
        response = redirect(provider.redirect(post("begin", dict(binding=binding, browser=browser))["request"]))
        response.set_cookie(COOKIE, browser, max_age=240, secure=True, httponly=True, samesite="None", path="/")
        return response

    def form(fields):
        require(request.mimetype == "application/x-www-form-urlencoded" and set(request.form) == fields
                and all(len(request.form.getlist(k)) == 1 for k in fields))
        cookies = request.cookies.getlist(COOKIE)
        require(len(cookies) == 1 and hex64(cookies[0]))
        return cookies[0]

    @app.post("/saml/acs")
    def callback():
        browser = form({"SAMLResponse"})
        review = post("callback", dict(browser=browser, response=request.form["SAMLResponse"]))
        expiry = datetime.fromtimestamp(review["expires"], timezone.utc).strftime("%H:%M:%S")
        return render_template_string(PAGE, expiry=expiry, **review)

    @app.post("/decision")
    def confirm():
        require(request.headers.get("Origin") == ORIGIN)
        browser = form({"choice", "csrf"})
        value = post("decision", dict(browser=browser, origin=ORIGIN, **request.form.to_dict()))
        require(value["choice"] == request.form["choice"])
        response = make_response("Cancelled." if value["choice"] == "cancel" else
                                 "Decision recorded. Check the deployment journal for the result.")
        response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="None", path="/")
        return response
    return app
