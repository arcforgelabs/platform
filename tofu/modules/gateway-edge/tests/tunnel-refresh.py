#!/usr/bin/env python3
"""Real pinned providers, synthetic loopback HTTP only; no Cloudflare credentials.

TOFU=/path/to/tofu python3 -I tests/tunnel-refresh.py [--baseline|--customer]
The baseline option omits the new input, reproducing the old known-tunnel GET.
No remote backend, production state, connector or paid resource is used.
"""
import base64
import http.server
import json
import os
from pathlib import Path
import subprocess
import sys
import textwrap
import tempfile
import threading

module = Path(__file__).resolve().parents[1]
tofu = os.environ.get("TOFU", "tofu")
uuid = "11111111-2222-4333-8444-555555555555"
account = "00000000000000000000000000000001"
requests = []
created = {}
customer = "--customer" in sys.argv
decoder_token = "synthetic-legacy-connector-token" if customer else None


class API(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def respond(self, status, result):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"success": status == 200, "errors": [] if status == 200 else [{"code": 10000, "message": "Tunnel Write denied"}], "messages": [], "result": result}).encode())

    def do_POST(self):
        requests.append(("POST", self.path))
        assert self.path == f"/accounts/{account}/cfd_tunnel"
        created.update(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.respond(200, dict(created, id=uuid, account_tag=account, created_at="2026-01-01T00:00:00Z", deleted_at=None))

    def do_GET(self):
        requests.append(("GET", self.path))
        if self.path.endswith("/token"):
            if decoder_token is None:
                self.respond(403, None)
            else:
                self.respond(200, decoder_token)
        else:
            assert self.path == f"/accounts/{account}/cfd_tunnel/{uuid}"
            # Cloudflare does not return the secret during refresh. The provider
            # must retain it; this fixture must not supply that behavior.
            self.respond(200, {"id": uuid, "name": created["name"], "config_src": "cloudflare", "account_tag": account, "created_at": "2026-01-01T00:00:00Z", "deleted_at": None})


with tempfile.TemporaryDirectory(prefix="tunnel-refresh-") as temp:
    root = Path(temp)
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "LANG", "LC_ALL", "SSL_CERT_FILE", "SSL_CERT_DIR")}
    env.update(HOME=temp, TF_IN_AUTOMATION="1", CHECKPOINT_DISABLE="1", NO_PROXY="127.0.0.1,localhost")
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), API) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        mode = "" if "--baseline" in sys.argv or customer else "retain_tunnel_secret = true"
        (root / "main.tf").write_text(f'''terraform {{
  required_providers {{
    cloudflare = {{ source = "cloudflare/cloudflare", version = "5.27.0" }}
  }}
}}
provider "cloudflare" {{
  api_token = "synthetic-test-only-0000000000000000000000"
  base_url = "http://127.0.0.1:{server.server_port}"
}}
module "edge" {{
  source = "{module}"
  {mode}
  name = "test"
  hostname = "test.example"
  widget_hostname = "widgets.example"
  tunnel_name = "test-gw"
  backup_bucket = "test-backups"
  dns_comment = "offline test"
  staff_emails = ["staff@example.org"]
  support_group_id = "support"
  account_id = "{account}"
  zone_id = "00000000000000000000000000000002"
  team_name = "test-team"
  identity_provider_id = "test-idp"
}}
output "host_secrets" {{
  sensitive = true
  value = module.edge.host_secrets
}}
''')

        def run(*args, ok=True):
            p = subprocess.run([tofu, *args], cwd=root, env=env, text=True, capture_output=True, timeout=120)
            if ok and p.returncode:
                # Synthetic fixture only. Do not reuse this runner with secrets.
                raise AssertionError(p.stdout + p.stderr)
            return p

        run("init", "-backend=false", "-input=false", "-no-color")
        run("validate", "-no-color")
        run("plan", "-input=false", "-no-color", "-out=new.plan")
        assert not requests, "A new tunnel's token must wait for its UUID"
        run("apply", "-auto-approve", "-input=false", "-no-color", "-target=module.edge.cloudflare_zero_trust_tunnel_cloudflared.gateway")
        requests.clear()
        second = run("plan", "-input=false", "-no-color", "-out=known.plan", ok=False)
        if customer:
            assert second.returncode == 0, second.stdout + second.stderr
            assert any(path.endswith("/token") for _, path in requests), "Default customer mode must still fetch the vendor connector token"
            assert "tunnel_secret" not in created, "Default mode must not set or rotate the customer secret"
            run("apply", "-refresh-only", "-auto-approve", "-input=false", "-no-color")
            # Reproduce pre-count state, then prove the retained moved block.
            indexed = "module.edge.data.cloudflare_zero_trust_tunnel_cloudflared_token.gateway[0]"
            original = indexed[:-3]
            run("state", "mv", indexed, original)
            run("plan", "-input=false", "-no-color", "-out=moved.plan")
            moved = json.loads(run("show", "-json", "moved.plan").stdout)
            run("apply", "-refresh-only", "-auto-approve", "-input=false", "-no-color")
            addresses = run("state", "list").stdout.splitlines()
            assert indexed in addresses and original not in addresses, "Old data state must resolve to the retained indexed address"
            output = moved["planned_values"]["outputs"]["host_secrets"]
            assert output["sensitive"] is True and output["value"] == {"tunnel_token": decoder_token}
            assert not any(c["type"] == "random_bytes" for c in moved["resource_changes"])
            server.shutdown()
            print("PASS: customer default token semantics, no generated secret, original token data state move and sensitive output")
            sys.exit(0)
        assert not any(path.endswith("/token") for _, path in requests), "REGRESSION: known-tunnel refreshed plan requests write-only /token"
        assert second.returncode == 0, second.stdout + second.stderr
        assert requests == [("GET", f"/accounts/{account}/cfd_tunnel/{uuid}")], requests
        assert created["config_src"] == "cloudflare"
        secret = created["tunnel_secret"]
        assert len(base64.b64decode(secret, validate=True)) == 32
        plan = json.loads(run("show", "-json", "known.plan").stdout)
        output = plan["planned_values"]["outputs"]["host_secrets"]
        assert output["sensitive"] is True
        token = output["value"]["tunnel_token"]
        decoded = json.loads(base64.b64decode(token, validate=True))
        assert decoded == {"a": account, "s": secret, "t": uuid}
        assert secret not in second.stdout and token not in second.stdout, "Plain plan must redact credentials"
        resources = plan["planned_values"]["root_module"]["child_modules"][0]["resources"]
        assert not any(r["type"] == "cloudflare_zero_trust_tunnel_cloudflared_token" for r in resources)
        changes = {c["address"]: c["change"]["actions"] for c in plan["resource_changes"]}
        assert changes["module.edge.cloudflare_zero_trust_tunnel_cloudflared.gateway"] == ["no-op"]
        assert changes["module.edge.random_bytes.tunnel[0]"] == ["no-op"]
        # The real cloudflared token command runs ParseToken and Credentials,
        # writing its decoded Go []byte/UUID fields without starting a connector.
        # Only this separate phase serves /token, on loopback with fake auth.
        cloudflared = os.environ.get("CLOUDFLARED", "cloudflared")
        version = subprocess.run([cloudflared, "--version"], capture_output=True, text=True, check=True).stdout.strip()
        cert = root / "cert.pem"
        cert_payload = base64.b64encode(json.dumps({"zoneID": "test-zone", "accountID": account, "apiToken": "synthetic-test-only"}).encode()).decode()
        cert.write_text("-----BEGIN ARGO TUNNEL TOKEN-----\n" + "\n".join(textwrap.wrap(cert_payload, 64)) + "\n-----END ARGO TUNNEL TOKEN-----\n")
        decoder_env = dict(env, HTTP_PROXY="http://127.0.0.1:1", HTTPS_PROXY="http://127.0.0.1:1", NO_AUTOUPDATE="true")
        (root / "config.yml").write_text("{}\n")
        command = [cloudflared, "tunnel", "--config", str(root / "config.yml"), "--no-autoupdate", "--origincert", str(cert), "--api-url", f"http://127.0.0.1:{server.server_port}", "token", "--cred-file", str(root / "decoded.json"), uuid]
        decoder_token = token
        result = subprocess.run(command, cwd=root, env=decoder_env, capture_output=True, text=True, timeout=20)
        assert result.returncode == 0, result.stdout + result.stderr
        credentials = json.loads((root / "decoded.json").read_text())
        assert credentials["AccountTag"] == account and credentials["TunnelID"] == uuid
        assert base64.b64decode(credentials["TunnelSecret"], validate=True) == base64.b64decode(secret, validate=True)
        (root / "decoded.json").unlink()
        decoder_token = base64.b64encode(json.dumps(dict(decoded, s="not base64!")).encode()).decode()
        invalid = subprocess.run(command, cwd=root, env=decoder_env, capture_output=True, text=True, timeout=20)
        assert invalid.returncode != 0 and not (root / "decoded.json").exists(), "Actual decoder must reject malformed secret encoding"
        print("PASS: actual " + version + " decoded account, 32 secret bytes and UUID; invalid base64 secret refused")
        server.shutdown()
print("PASS: real provider create, secret retention, known-tunnel refreshed read-only plan, token wire contract and sensitive output")
