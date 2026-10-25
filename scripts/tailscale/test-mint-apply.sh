#!/usr/bin/env bash
# Offline tests for mint_apply_oauth (fake local API). Exit 0 only if ALL PASS.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="$HERE"

tmp="$(mktemp -d)"
# shellcheck disable=SC2064
trap 'rm -rf "$tmp"; [[ -n "${FAKE_PID:-}" ]] && kill "$FAKE_PID" 2>/dev/null || true' EXIT

pass=0
fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "OK: $*"; pass=$((pass + 1)); }

# --- scope_ok unit (against *requested*, not merely default) ---
python3 - <<'PY'
from mint_apply_oauth import scope_ok, APPLY_OAUTH_SCOPES, FORBIDDEN_SCOPES

full = frozenset(APPLY_OAUTH_SCOPES.split())
narrow = frozenset("policy_file devices:core:read".split())
assert scope_ok(APPLY_OAUTH_SCOPES, full)
assert scope_ok("policy_file devices:core:read", narrow)
assert scope_ok("policy_file devices:core:read", full)  # subset of requested OK
assert not scope_ok(None, full)
assert not scope_ok("", full)
assert not scope_ok("   ", full)
assert not scope_ok(APPLY_OAUTH_SCOPES + " all", full)
assert not scope_ok(APPLY_OAUTH_SCOPES + " log_streaming", full)
assert not scope_ok("log_streaming", full)
assert not scope_ok("policy_file log_streaming:read", full)
# Broader than *requested* even if still ⊆ default → refuse
assert not scope_ok(APPLY_OAUTH_SCOPES, narrow)
assert "dns" not in APPLY_OAUTH_SCOPES.split()
assert not scope_ok("dns", full)
assert FORBIDDEN_SCOPES == frozenset({"all", "log_streaming", "log_streaming:read"})
print("scope_ok unit ok")
PY
ok "scope_ok unit (vs requested)"

# --- refuse bad --scopes / TAILSCALE_BASE_URL outside drill ---
set +e
out=$(TAILSCALE_OAUTH_CLIENT_ID=x TAILSCALE_OAUTH_CLIENT_SECRET=y \
  python3 "$HERE/mint_apply_oauth.py" --scopes "all" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "should refuse --scopes all"
echo "$out" | grep -q "refusing requested scopes" || fail "bad scopes msg: $out"
ok "refuse --scopes all"

set +e
out=$(TAILSCALE_OAUTH_CLIENT_ID=x TAILSCALE_OAUTH_CLIENT_SECRET=y \
  TAILSCALE_BASE_URL=https://evil.example \
  python3 "$HERE/mint_apply_oauth.py" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "should refuse BASE_URL override"
echo "$out" | grep -q "refusing TAILSCALE_BASE_URL" || fail "base url msg: $out"
ok "refuse TAILSCALE_BASE_URL outside drill"

set +e
out=$(python3 "$HERE/mint_apply_oauth.py" --drill 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "should need creds"
echo "$out" | grep -qi 'client_id\|creds' || fail "creds msg: $out"
ok "refuse missing creds"

# --- Fake API e2e ---
python3 - "$tmp/fake_port" <<'PY' &
import json, sys, urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

port_file = sys.argv[1]
WANT = (
    "policy_file devices:core:read devices:posture_attributes "
    "dns:read feature_settings:read"
)

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        if self.path != "/api/v2/oauth/token":
            self.send_error(404)
            return
        n = int(self.headers.get("Content-Length", "0"))
        form = urllib.parse.parse_qs(self.rfile.read(n).decode())
        cid = (form.get("client_id") or [""])[0]
        csec = (form.get("client_secret") or [""])[0]
        scope = (form.get("scope") or [""])[0]
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        if cid == "ok" and csec == "ok-secret":
            if scope != WANT:
                self.wfile.write(b'{"error":"bad_scope"}')
                return
            self.wfile.write(json.dumps({
                "access_token": "tok-apply-ok",
                "token_type": "Bearer",
                "expires_in": 3600,
                "scope": WANT,
            }).encode())
            return
        if cid == "overbroad" and csec == "x":
            # Returns full WANT even when client requested a subset.
            self.wfile.write(json.dumps({
                "access_token": "tok-over",
                "expires_in": 3600,
                "scope": WANT,
            }).encode())
            return
        if cid == "broad":
            self.wfile.write(json.dumps({
                "access_token": "tok-broad",
                "expires_in": 3600,
                "scope": WANT + " all",
            }).encode())
            return
        if cid == "logstream":
            self.wfile.write(json.dumps({
                "access_token": "tok-ls",
                "expires_in": 3600,
                "scope": WANT + " log_streaming",
            }).encode())
            return
        if cid == "noscope":
            self.wfile.write(json.dumps({
                "access_token": "tok-noscope",
                "expires_in": 3600,
            }).encode())
            return
        if cid == "empty":
            self.wfile.write(json.dumps({
                "access_token": "tok-empty",
                "expires_in": 3600,
                "scope": "",
            }).encode())
            return
        self.wfile.write(b'{"error":"bad"}')

srv = HTTPServer(("127.0.0.1", 0), H)
with open(port_file, "w", encoding="utf-8") as f:
    f.write(str(srv.server_address[1]))
srv.serve_forever()
PY
FAKE_PID=$!
for _ in $(seq 1 50); do
  [[ -s "$tmp/fake_port" ]] && break
  sleep 0.05
done
[[ -s "$tmp/fake_port" ]] || fail "fake server did not start"
PORT="$(cat "$tmp/fake_port")"
export TAILSCALE_BASE_URL="http://127.0.0.1:${PORT}"

run_mint() {
  local cid="$1" csec="$2"
  TAILSCALE_OAUTH_CLIENT_ID="$cid" TAILSCALE_OAUTH_CLIENT_SECRET="$csec" \
    python3 "$HERE/mint_apply_oauth.py" --drill
}

tok=$(run_mint ok ok-secret 2>"$tmp/stderr")
[[ "$tok" == "tok-apply-ok" ]] || fail "want tok-apply-ok got $tok"
grep -q "no log_streaming" "$tmp/stderr" || fail "stderr missing no log_streaming"
grep -qi 'policy_file can still edit logstream grant\|R1' "$tmp/stderr" \
  || fail "stderr missing policy_file/R1 grant note"
ok "mint happy path"

set +e
run_mint broad x 2>"$tmp/stderr" >/dev/null
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "should refuse all in granted"
grep -qi "refusing token scope\|broader\|forbidden\|all" "$tmp/stderr" || fail "broad msg: $(cat "$tmp/stderr")"
ok "refuse granted all"

set +e
run_mint logstream x 2>"$tmp/stderr" >/dev/null
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "should refuse log_streaming"
grep -qi "log_streaming\|forbidden\|refusing" "$tmp/stderr" || fail "ls msg: $(cat "$tmp/stderr")"
ok "refuse granted log_streaming"

set +e
run_mint noscope x 2>"$tmp/stderr" >/dev/null
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "should refuse missing scope"
ok "refuse missing scope"

set +e
run_mint empty x 2>"$tmp/stderr" >/dev/null
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "should refuse empty scope"
ok "refuse empty scope"

# Broader than *requested* (still ⊆ default) must refuse
set +e
TAILSCALE_OAUTH_CLIENT_ID=overbroad TAILSCALE_OAUTH_CLIENT_SECRET=x \
  python3 "$HERE/mint_apply_oauth.py" --drill \
  --scopes "policy_file devices:core:read" 2>"$tmp/stderr" >/dev/null
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "should refuse granted broader than requested"
grep -qi 'broader\|refusing token scope\|requested' "$tmp/stderr" \
  || fail "broader-than-requested msg: $(cat "$tmp/stderr")"
ok "refuse granted broader than requested"

# --creds-stdin (pipe; no plaintext temp)
tok=$(printf '%s' '{"client_id":"ok","client_secret":"ok-secret"}' \
  | python3 "$HERE/mint_apply_oauth.py" --drill --creds-stdin 2>"$tmp/stderr")
[[ "$tok" == "tok-apply-ok" ]] || fail "stdin mint want tok-apply-ok got $tok"
ok "mint via --creds-stdin (no plaintext temp)"

grep -qi 'unverified' "$HERE/mint_apply_oauth.py" || fail "mint_apply_oauth missing unverified note"
grep -qi 'no plaintext temp' "$HERE/mint-apply-token" || fail "mint-apply-token missing no-temp note"
grep -qi 'logstream@tailscale\|logstream grant' "$HERE/README.md" || fail "README missing grant vs config"
ok "wording: unverified scope + no temp + grant vs config"

# Opener: NoRedirectHandler present; empty ProxyHandler({}) replaces default
# (ProxyHandler may not appear in .handlers when proxies=={} — same as #137).
python3 - <<'PY'
import urllib.request as ur
from export_fetch import build_opener, NoRedirectHandler

o = build_opener(insecure_http=True)
assert any(isinstance(h, NoRedirectHandler) for h in o.handlers)

orig = ur.getproxies
ur.getproxies = lambda: {"http": "http://evil:1", "https": "http://evil:1"}
try:
    o2 = build_opener(insecure_http=True)
    for h in o2.handlers:
        if isinstance(h, ur.ProxyHandler) and h.proxies:
            raise SystemExit(f"proxy leak: {h.proxies}")
finally:
    ur.getproxies = orig
print("opener ok")
PY
ok "opener NoRedirect + no proxy leak"

echo "test-mint-apply: ALL PASS ($pass cases)"
