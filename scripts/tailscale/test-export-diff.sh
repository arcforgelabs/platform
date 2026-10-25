#!/usr/bin/env bash
# Offline tests for hujson_util + diff-policy + export-live (fake local API).
# Exit 0 only if ALL PASS.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
export PYTHONPATH="$HERE"

tmp="$(mktemp -d)"
# shellcheck disable=SC2064
trap 'rm -rf "$tmp"; [[ -n "${FAKE_PID:-}" ]] && kill "$FAKE_PID" 2>/dev/null || true' EXIT

pass=0
fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "OK: $*"; pass=$((pass + 1)); }

# --- HuJSON string-aware parse ---
python3 - <<'PY'
from hujson_util import load_hujson, canonical, ports_cover, dst_matches_tags

o = load_hujson('{ "a": 1, // comment\n "b": "x//y" }')
assert o["b"] == "x//y", o
o = load_hujson('{ "a": 1, /* block */ "b": 2 }')
assert o == {"a": 1, "b": 2}
o = load_hujson('{ "s": "a,]" , "t": "x" }')
assert o["s"] == "a,]", o
o = load_hujson('{ "grants": [ { "src": ["a"], "dst": ["b"], "ip": ["tcp:22"], }, ], }')
assert o["grants"][0]["ip"] == ["tcp:22"]
a = canonical({"grants": [{"src": ["a"], "dst": ["b"], "ip": ["tcp:22"]}, {"src": ["c"], "dst": ["d"], "ip": ["tcp:1"]}]})
b = canonical({"grants": [{"src": ["c"], "dst": ["d"], "ip": ["tcp:1"]}, {"src": ["a"], "dst": ["b"], "ip": ["tcp:22"]}]})
assert a == b
assert ports_cover("tcp:11434", 11434)
assert ports_cover("tcp:11434-11436", 11435)
assert ports_cover("11434", 11434)
assert ports_cover("tcp:*", 11434)
assert ports_cover("*", 22)
assert ports_cover("tag:x:*", 11434)
assert not ports_cover("tcp:22", 11434)
assert not ports_cover("udp:11434", 11434, proto="tcp")
assert ports_cover("udp:11434", 11434, proto="udp")
assert dst_matches_tags("*", {"tag:openclaw-gateway"})
assert dst_matches_tags("*:*", {"tag:openclaw-gateway"})
assert dst_matches_tags("*:11434", {"tag:openclaw-gateway"})
assert dst_matches_tags("tag:openclaw-gateway:*", {"tag:openclaw-gateway"})
print("hujson_util unit OK")
PY
ok "hujson_util units"

# Parse error → exit 3
mkdir -p "$tmp/bad"
echo '{ broken' >"$tmp/bad/policy.live.json"
printf '%s\n' '# name	tags	addresses' 'prod-arc-haven	tag:openclaw-gateway	100.64.0.9' >"$tmp/bad/devices.live.tsv"
echo '{ "grants": [] }' >"$tmp/bad/repo.hujson"
set +e
"$HERE/diff-policy" --export "$tmp/bad" --repo "$tmp/bad/repo.hujson"
ec=$?
set -e
[[ "$ec" -eq 3 ]] || fail "parse error want exit 3 got $ec"
ok "parse error exit 3"

# Top-level non-object → exit 3 (not traceback 1)
mkdir -p "$tmp/arr/export"
echo '[1,2,3]' >"$tmp/arr/export/policy.live.json"
printf '%s\n' '# name	tags	addresses' 'prod-arc-haven	tag:openclaw-gateway	1' >"$tmp/arr/export/devices.live.tsv"
echo '{ "grants": [] }' >"$tmp/arr/repo.hujson"
set +e
"$HERE/diff-policy" --export "$tmp/arr/export" --repo "$tmp/arr/repo.hujson" 2>"$tmp/arr.err"
ec=$?
set -e
[[ "$ec" -eq 3 ]] || fail "non-object want exit 3 got $ec"
grep -q PARSE_ERROR "$tmp/arr.err" || fail "non-object missing PARSE_ERROR"
ok "top-level non-object exit 3"

# Missing TSV → exit 2
mkdir -p "$tmp/notsv"
echo '{}' >"$tmp/notsv/policy.live.json"
set +e
"$HERE/diff-policy" --export "$tmp/notsv" --repo "$tmp/bad/repo.hujson"
ec=$?
set -e
[[ "$ec" -eq 2 ]] || fail "missing TSV want exit 2 got $ec"
ok "missing TSV exit 2"

# Match with model ports dst-scoped
mkdir -p "$tmp/match/export"
cat >"$tmp/match/export/policy.live.hujson" <<'EOF'
{
  "tagOwners": { "tag:workstation": ["autogroup:owner"], "tag:gateway": ["autogroup:owner"], "tag:openclaw-gateway": ["autogroup:owner"] },
  "grants": [
    { "src": ["tag:gateway"], "dst": ["tag:workstation"], "ip": ["tcp:11434", "tcp:11436"] },
    { "src": ["group:operators"], "dst": ["tag:openclaw-gateway"], "ip": ["tcp:2222"] },
  ],
}
EOF
cat >"$tmp/match/repo.hujson" <<'EOF'
{
  // repo order differs; trailing commas
  "grants": [
    { "src": ["group:operators"], "dst": ["tag:openclaw-gateway"], "ip": ["tcp:2222"], },
    { "src": ["tag:gateway"], "dst": ["tag:workstation"], "ip": ["tcp:11436", "tcp:11434"], },
  ],
  "tagOwners": {
    "tag:openclaw-gateway": ["autogroup:owner"],
    "tag:gateway": ["autogroup:owner"],
    "tag:workstation": ["autogroup:owner"],
  },
}
EOF
printf '%s\n' '# name	tags	addresses' 'prod-arc-haven	tag:openclaw-gateway	100.64.0.9' \
  >"$tmp/match/export/devices.live.tsv"
"$HERE/diff-policy" --export "$tmp/match/export" --repo "$tmp/match/repo.hujson"
ok "canonical match (order/comments)"

python3 - <<'PY'
from hujson_util import ports_cover
assert ports_cover("tcp:11434-11436", 11434) and ports_cover("tcp:11434-11436", 11436)
print("range cover OK")
PY
ok "port ranges"

# Port on unrelated dst must NOT invent Haven drift when policies equal
mkdir -p "$tmp/scope/export"
cat >"$tmp/scope/export/policy.live.hujson" <<'EOF'
{
  "tagOwners": { "tag:other": ["autogroup:owner"], "tag:openclaw-gateway": ["autogroup:owner"] },
  "grants": [
    { "src": ["tag:gateway"], "dst": ["tag:other"], "ip": ["tcp:11434", "tcp:11436"] }
  ]
}
EOF
cp "$tmp/scope/export/policy.live.hujson" "$tmp/scope/repo.hujson"
printf '%s\n' '# name	tags	addresses' 'prod-arc-haven	tag:openclaw-gateway	100.64.0.9' \
  >"$tmp/scope/export/devices.live.tsv"
"$HERE/diff-policy" --export "$tmp/scope/export" --repo "$tmp/scope/repo.hujson"
ok "dst-scoped: unrelated 11434 does not invent Haven drift when policies equal"

# Live has model ports to workstation; repo does not
mkdir -p "$tmp/ports/export"
cat >"$tmp/ports/export/policy.live.hujson" <<'EOF'
{
  "tagOwners": { "tag:workstation": ["autogroup:owner"], "tag:openclaw-gateway": ["autogroup:owner"] },
  "grants": [
    { "src": ["tag:gateway"], "dst": ["tag:workstation"], "ip": ["tcp:11434", "tcp:11436"] }
  ]
}
EOF
cat >"$tmp/ports/repo.hujson" <<'EOF'
{
  "tagOwners": { "tag:workstation": ["autogroup:owner"], "tag:openclaw-gateway": ["autogroup:owner"] },
  "grants": []
}
EOF
printf '%s\n' '# name	tags	addresses' 'prod-arc-haven	tag:openclaw-gateway	100.64.0.9' \
  >"$tmp/ports/export/devices.live.tsv"
set +e
out="$("$HERE/diff-policy" --export "$tmp/ports/export" --repo "$tmp/ports/repo.hujson" 2>&1)"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "model port drift want 1 got $ec"
echo "$out" | grep -q 'tag:workstation' || fail "workstation flag missing: $out"
ok "workstation model port drift (not pooled as Haven-only)"

# Untagged Haven device
mkdir -p "$tmp/notag/export"
echo '{ "tagOwners": {}, "grants": [] }' >"$tmp/notag/export/policy.live.hujson"
echo '{ "tagOwners": {}, "grants": [] }' >"$tmp/notag/repo.hujson"
printf '%s\n' '# name	tags	addresses' 'prod-arc-haven		100.64.0.9' >"$tmp/notag/export/devices.live.tsv"
set +e
"$HERE/diff-policy" --export "$tmp/notag/export" --repo "$tmp/notag/repo.hujson"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "untagged Haven want 1 got $ec"
ok "untagged Haven device"

# Legacy acl *:* / *:11434 must Haven-flag when repo lacks tcp model port
mkdir -p "$tmp/wild/export"
cat >"$tmp/wild/export/policy.live.json" <<'EOF'
{
  "tagOwners": {"tag:openclaw-gateway": ["autogroup:owner"]},
  "acls": [{"action": "accept", "src": ["*"], "dst": ["*:11434"]}]
}
EOF
cat >"$tmp/wild/repo.hujson" <<'EOF'
{ "tagOwners": {"tag:openclaw-gateway": ["autogroup:owner"]}, "grants": [], "acls": [] }
EOF
printf '%s\n' '# name	tags	addresses' 'prod-arc-haven	tag:openclaw-gateway	1' >"$tmp/wild/export/devices.live.tsv"
set +e
out="$("$HERE/diff-policy" --export "$tmp/wild/export" --repo "$tmp/wild/repo.hujson" 2>&1)"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "wildcard acl want 1 got $ec"
echo "$out" | grep -q 'tcp:11434' || fail "wildcard *:11434 should flag tcp Haven: $out"
ok "legacy *:11434 Haven flag"

# udp:11434 must NOT be reported as tcp Haven drift when policies equal on tcp
mkdir -p "$tmp/udp/export"
cat >"$tmp/udp/export/policy.live.json" <<'EOF'
{
  "tagOwners": {"tag:openclaw-gateway": ["autogroup:owner"]},
  "grants": [{"src": ["tag:gateway"], "dst": ["tag:openclaw-gateway"], "ip": ["udp:11434"]}]
}
EOF
cp "$tmp/udp/export/policy.live.json" "$tmp/udp/repo.json"
printf '%s\n' '# name	tags	addresses' 'prod-arc-haven	tag:openclaw-gateway	1' >"$tmp/udp/export/devices.live.tsv"
"$HERE/diff-policy" --export "$tmp/udp/export" --repo "$tmp/udp/repo.json"
ok "udp:11434 does not invent tcp Haven drift"

# Non-object grants → exit 3
mkdir -p "$tmp/gobj/export"
echo '{ "grants": ["nope"] }' >"$tmp/gobj/export/policy.live.json"
echo '{ "grants": [] }' >"$tmp/gobj/repo.json"
printf '%s\n' '# name	tags	addresses' 'prod-arc-haven	tag:openclaw-gateway	1' >"$tmp/gobj/export/devices.live.tsv"
set +e
"$HERE/diff-policy" --export "$tmp/gobj/export" --repo "$tmp/gobj/repo.json" 2>"$tmp/gobj.err"
ec=$?
set -e
[[ "$ec" -eq 3 ]] || fail "non-object grant want 3 got $ec"
grep -q PARSE_ERROR "$tmp/gobj.err" || fail "non-object grant missing PARSE_ERROR"
ok "non-object grants exit 3"

# String with // inside must not break equality
mkdir -p "$tmp/str/export"
cat >"$tmp/str/export/policy.live.hujson" <<'EOF'
{ "tagOwners": { "tag:openclaw-gateway": ["autogroup:owner"] }, "grants": [], "hosts": { "x": "1.2.3.4" }, "tests": [ { "src": "a", "accept": ["b"], "deny": ["c//d"] } ] }
EOF
cp "$tmp/str/export/policy.live.hujson" "$tmp/str/repo.hujson"
printf '%s\n' '# name	tags	addresses' 'prod-arc-haven	tag:openclaw-gateway	1' >"$tmp/str/export/devices.live.tsv"
"$HERE/diff-policy" --export "$tmp/str/export" --repo "$tmp/str/repo.hujson"
ok "string containing //"

# Missing repo
set +e
"$HERE/diff-policy" --export "$tmp/match/export" --repo "$ROOT/tofu/tailscale/policy.hujson"
ec=$?
set -e
[[ "$ec" -eq 2 ]] || fail "missing repo want 2 got $ec"
ok "missing repo exit 2"

# --- Fake local API e2e for export-live (OAuth from file + injection) ---
python3 - "$tmp/fake_port" <<'PY' &
import json, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

port_file = sys.argv[1]

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        if self.path != "/api/v2/oauth/token":
            self.send_error(404)
            return
        n = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(n).decode("utf-8")
        # Must receive form-encoded client_id/secret from file parse
        if "client_id=read-client" not in body or "client_secret=read-secret" not in body:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b'{"error":"bad_creds"}')
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"access_token":"tok-from-file","token_type":"Bearer","expires_in":3600}')

    def do_GET(self):
        auth = self.headers.get("Authorization", "")
        if auth != "Bearer tok-from-file":
            self.send_response(401)
            self.end_headers()
            return
        if self.path.endswith("/acl"):
            payload = {
                "tagOwners": {"tag:openclaw-gateway": ["autogroup:owner"]},
                "grants": [],
            }
        elif self.path.endswith("/devices"):
            payload = {
                "devices": [
                    {
                        "name": "prod-arc-haven",
                        "tags": ["tag:openclaw-gateway"],
                        "addresses": ["100.64.0.9"],
                    }
                ]
            }
        else:
            self.send_error(404)
            return
        data = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

httpd = HTTPServer(("127.0.0.1", 0), H)
port = httpd.server_address[1]
open(port_file, "w").write(str(port))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
# Keep process alive
import time
while True:
    time.sleep(3600)
PY
FAKE_PID=$!
for _ in $(seq 1 50); do
  [[ -s "$tmp/fake_port" ]] && break
  sleep 0.05
done
[[ -s "$tmp/fake_port" ]] || fail "fake API did not start"
FAKE_PORT="$(cat "$tmp/fake_port")"

# Prove old repr+eval bug form executes shell (harness)
PWNED="$tmp/PWNED"
rm -f "$PWNED"
python3 - "$PWNED" <<'PY' >"$tmp/old_eval.sh"
import sys
pwned = sys.argv[1]
v = "x'$(touch %s)" % pwned
print("TAILSCALE_API_KEY=%s" % repr(v))
PY
set +e
( eval "$(cat "$tmp/old_eval.sh")" )
set -e
[[ -f "$PWNED" ]] || fail "harness: old eval reproduction did not create PWNED"
rm -f "$PWNED"

# Creds: OAuth from file (not env) + injection payload in a parsed KEY=VALUE line.
# New code must not create PWNED; OAuth must succeed with values from the file only.
cat >"$tmp/creds.env" <<EOF
TAILSCALE_OAUTH_CLIENT_ID=read-client
TAILSCALE_OAUTH_CLIENT_SECRET=read-secret
TAILSCALE_TAILNET=example.com
TAILSCALE_BASE_URL=http://127.0.0.1:${FAKE_PORT}
# Parsed value that would execute under repr+eval if ever assigned via eval:
INJECT_PROBE=x'\$(touch ${PWNED})
EOF
chmod 600 "$tmp/creds.env"

export ARCFORGE_TAILSCALE_EXPORT_DRILL=1
export ARCFORGE_TAILSCALE_READ_OK=1
unset TAILSCALE_OAUTH_CLIENT_ID TAILSCALE_OAUTH_CLIENT_SECRET TAILSCALE_API_KEY TAILSCALE_BASE_URL TAILSCALE_TAILNET
"$HERE/export-live" --out "$tmp/e2e-out" --creds "$tmp/creds.env"
[[ ! -f "$PWNED" ]] || fail "injection: PWNED was created — eval still present"
[[ -f "$tmp/e2e-out/policy.live.json" ]] || fail "e2e missing policy.live.json"
[[ -f "$tmp/e2e-out/devices.live.tsv" ]] || fail "e2e missing devices.live.tsv"
grep -q 'prod-arc-haven' "$tmp/e2e-out/devices.live.tsv" || fail "e2e devices missing haven"
# Secrets must not have been required from the environment
ok "e2e export-live OAuth-from-file + no injection"

# Injection in an actually-consumed field: API key with shell metacharacters
cat >"$tmp/creds-inject-key.env" <<EOF
TAILSCALE_API_KEY=x'\$(touch ${PWNED})
TAILSCALE_TAILNET=example.com
TAILSCALE_BASE_URL=http://127.0.0.1:${FAKE_PORT}
EOF
chmod 600 "$tmp/creds-inject-key.env"
set +e
"$HERE/export-live" --out "$tmp/inject-key-out" --creds "$tmp/creds-inject-key.env"
ec=$?
set -e
[[ ! -f "$PWNED" ]] || fail "API_KEY injection created PWNED"
# Request should fail auth (literal bad key), but must not shell-exec
[[ "$ec" -ne 0 ]] || fail "bad injected API key should not succeed"
ok "API_KEY injection does not eval (fails auth safely)"

# Drill must refuse non-localhost API
cat >"$tmp/creds-remote.env" <<EOF
TAILSCALE_OAUTH_CLIENT_ID=read-client
TAILSCALE_OAUTH_CLIENT_SECRET=read-secret
TAILSCALE_TAILNET=example.com
TAILSCALE_BASE_URL=https://api.tailscale.com
EOF
chmod 600 "$tmp/creds-remote.env"
set +e
"$HERE/export-live" --out "$tmp/drill-fail" --creds "$tmp/creds-remote.env" 2>"$tmp/drill.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "drill should refuse remote API"
grep -qi 'localhost\|drill' "$tmp/drill.err" || fail "drill refuse message missing"
ok "drill refuses non-localhost API"

# --host-file override refused
export ARCFORGE_TAILSCALE_EXPORT_DRILL=1
set +e
"$HERE/export-live" --out "$tmp/hf" --creds "$tmp/creds.env" --host-file /tmp/x 2>"$tmp/hf.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "--host-file should be refused"
grep -qi 'refusing --host-file' "$tmp/hf.err" || fail "--host-file refuse message missing"
ok "refuses --host-file override"

# Env host-file override refused
export ARCFORGE_TAILSCALE_EXPORT_HOST_FILE=/tmp/x
set +e
"$HERE/export-live" --out "$tmp/hfe" --creds "$tmp/creds.env" 2>"$tmp/hfe.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "HOST_FILE env should be refused"
grep -qi 'ARCFORGE_TAILSCALE_EXPORT_HOST_FILE\|refusing' "$tmp/hfe.err" || fail "env host-file refuse missing"
unset ARCFORGE_TAILSCALE_EXPORT_HOST_FILE
ok "refuses ARCFORGE_TAILSCALE_EXPORT_HOST_FILE"

# Without drill: missing fixed host file fails (open item); also pin blocks localhost redirect
unset ARCFORGE_TAILSCALE_EXPORT_DRILL
set +e
"$HERE/export-live" --out "$tmp/host-fail" --creds "$tmp/creds.env" 2>"$tmp/host.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "missing fixed host file / pin should fail"
grep -qiE 'open item|expected-hostname|missing|non-pinned|pins' "$tmp/host.err" || fail "host/pin message missing: $(cat "$tmp/host.err")"
ok "non-drill: host file required and/or API pin blocks redirect"

# Explicit: non-drill with redirected BASE_URL is refused even if host file existed —
# unit-test via export_fetch.py directly
set +e
python3 "$HERE/export_fetch.py" --creds "$tmp/creds.env" --out "$tmp/pin-out" --read-ok --host-now x 2>"$tmp/pin.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "non-drill should refuse localhost BASE_URL redirect"
grep -qi 'pin\|refusing' "$tmp/pin.err" || fail "pin message missing"
ok "normal mode pins https://api.tailscale.com"

kill "$FAKE_PID" 2>/dev/null || true
FAKE_PID=

echo "test-export-diff: ALL PASS ($pass cases)"
