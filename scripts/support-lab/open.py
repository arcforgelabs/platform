"""One local browser navigation, using Chatwoot CE's real sign-in endpoint."""
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import sys
from urllib.parse import quote

HOST = "127.0.0.1"
PORT = 32903
EMAIL = "support@example.com"
ACCOUNT = int(sys.argv[1])
CONVERSATION = int(sys.argv[2])


def sign_in():
    password = (Path(os.environ["CREDENTIALS_DIRECTORY"]) / "login").read_text().strip()
    conn = http.client.HTTPConnection(HOST, 32900, timeout=8)
    try:
        conn.request("POST", "/auth/sign_in", json.dumps(dict(email=EMAIL, password=password)),
                     {"Content-Type": "application/json", "Accept": "application/json"})
        res = conn.getresponse()
        if res.status != 200:
            raise ValueError("Local sign-in refused")
        user = json.load(res)["data"]
        if user["email"] != EMAIL or not any(a["id"] == ACCOUNT for a in user["accounts"]):
            raise ValueError("Unexpected lab identity")
        # Match dashboard/store/utils/api.js. Only the dashboard auth headers
        # belong in this JS-readable cookie. Never forward arbitrary headers.
        headers = {name: res.getheader(name) for name in
                   ("access-token", "client", "token-type", "uid", "expiry")}
        if not all(headers.values()) or headers["uid"] != EMAIL:
            raise ValueError("Missing local session")
        return quote(json.dumps(headers, separators=(",", ":")), safe="")
    finally:
        conn.close()


class Launch(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if (self.headers.get("Host") != f"{HOST}:{PORT}" or self.path != "/chatwoot"
                or self.headers.get("Sec-Fetch-Site") != "none"
                or self.headers.get("Sec-Fetch-Mode") != "navigate"
                or self.headers.get("Sec-Fetch-Dest") != "document"
                or self.headers.get("Origin") or self.headers.get("Referer")
                or self.headers.get("Sec-Purpose") or self.headers.get("Purpose")):
            self.send_error(403)
            return
        self.server.finished = True
        try:
            session = sign_in()
        except Exception as error:
            print("Local sign-in failed", type(error).__name__, flush=True)
            self.send_error(502, "Sign-in failed. Use the regular lab login.")
            return
        target = f"http://{HOST}:32900/app/accounts/{ACCOUNT}"
        if CONVERSATION:
            target += f"/conversations/{CONVERSATION}"
        self.send_response(303)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Set-Cookie", f"cw_d_session_info={session}; Path=/; SameSite=Lax")
        self.send_header("Location", target)
        self.end_headers()


with HTTPServer((HOST, PORT), Launch) as server:
    server.finished = False
    while not server.finished:
        server.handle_request()
