#!/usr/bin/env bash
# Offline tests for R1 Rig round-6 + Ark pull path (no live / no provision).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TS="$(cd "$HERE/../tailscale" && pwd)"
export PYTHONPATH="$HERE:$TS${PYTHONPATH:+:$PYTHONPATH}"
tmp="$(mktemp -d)"
# shellcheck disable=SC2064
trap 'rm -rf "$tmp"; [[ -n "${FAKE_PID:-}" ]] && kill "$FAKE_PID" 2>/dev/null || true' EXIT

pass=0
fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "OK: $*"; pass=$((pass + 1)); }

# Loki host is committed in loki_config.py — no env override.

# --- test SSH key for mandatory signatures ---
ssh-keygen -t ed25519 -N '' -f "$tmp/test_key" -C r1-test >/dev/null
printf 'samuel namespaces="tailscale-acl-apply" %s\n' "$(cat "$tmp/test_key.pub")" >"$tmp/allowed_signers"

cat >"$tmp/policy.json" <<'EOF'
{
  "tagOwners": {
    "tag:gateway": ["autogroup:owner"],
    "tag:ts-audit-relay": ["autogroup:owner"],
    "tag:monitoring": ["autogroup:owner"],
    "tag:openclaw-gateway": ["autogroup:owner"]
  },
  "hosts": {
    "prod-arc-ts-audit-relay": "100.64.0.50",
    "relay-alias": "100.64.0.50",
    "prod-monitoring": "100.106.211.104"
  },
  "grants": [
    {"src": ["tag:gateway"], "dst": ["tag:workstation"], "ip": ["tcp:22"]},
    {"src": ["logstream@tailscale"], "dst": ["tag:ts-audit-relay"], "ip": ["tcp:8088"]}
  ]
}
EOF
POLICY_HASH="$(python3 -c "
import json,hashlib,sys
sys.path.insert(0,'$TS')
from hujson_util import canonical
print(hashlib.sha256(canonical(json.load(open('$tmp/policy.json'))).encode()).hexdigest())
")"

sign_receipt() {
  local receipt="$1" outmsg="$2"
  python3 - "$receipt" >"$outmsg" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]))
print(f"plan_sha256={r['plan_sha256']}")
print(f"commit={r['commit']}")
print(f"target={r.get('target','tofu/tailscale')}")
print(f"policy_sha256={r['policy_sha256']}")
print(f"token_minted_at={r['token_minted_at']}")
print(f"token_expires_at={r['token_expires_at']}")
PY
  ssh-keygen -Y sign -f "$tmp/test_key" -n tailscale-acl-apply "$outmsg" >/dev/null
}

cat >"$tmp/receipt.json" <<EOF
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "abc123",
  "policy_sha256": "${POLICY_HASH}",
  "commit": "deadbeef",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-10-25T10:00:00Z",
  "token_expires_at": "2026-10-25T11:00:00Z",
  "operator": "samuel@arcforge.au"
}
EOF
sign_receipt "$tmp/receipt.json" "$tmp/msg.txt"
SIG="$tmp/msg.txt.sig"
[[ -f "$SIG" ]] || fail "ssh-keygen -Y sign failed"

python3 - "$tmp/policy.json" "$tmp/audit-ok.json" <<'PY'
import json, sys
pol = json.load(open(sys.argv[1]))
json.dump({
  "version": "1.1", "tailnetId": "example.com",
  "logs": [{
    "action": "UPDATE",
    "eventTime": "2026-10-25T10:15:00.000000000Z",
    "type": "CONFIG",
    "eventGroupID": "g-policy-1",
    "origin": "API",
    "actor": {"type": "USER", "loginName": "samuel@arcforge.au"},
    "target": {"type": "TAILNET", "name": "example.com", "property": "ACL"},
    "old": {"grants": []},
    "new": pol,
  }],
}, open(sys.argv[2], "w"))
PY

"$HERE/match-receipt-to-audit.py" \
  --receipt "$tmp/receipt.json" --audit "$tmp/audit-ok.json" \
  --policy-at-commit "$tmp/policy.json" \
  --signature "$SIG" --allowed-signers "$tmp/allowed_signers"
ok "match with mandatory signature + in-window event"

# 5-month window even if signed → reject
cat >"$tmp/receipt-long.json" <<EOF
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "abc123",
  "policy_sha256": "${POLICY_HASH}",
  "commit": "deadbeef",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-05-01T10:00:00Z",
  "token_expires_at": "2026-10-01T10:00:00Z",
  "operator": "samuel@arcforge.au"
}
EOF
sign_receipt "$tmp/receipt-long.json" "$tmp/msg-long.txt"
set +e
"$HERE/match-receipt-to-audit.py" \
  --receipt "$tmp/receipt-long.json" --audit "$tmp/audit-ok.json" \
  --policy-at-commit "$tmp/policy.json" \
  --signature "$tmp/msg-long.txt.sig" --allowed-signers "$tmp/allowed_signers" 2>"$tmp/long.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "5-month window should be refused"
grep -qi '1h\|window\|hour' "$tmp/long.err" || fail "window message missing"
ok "rejects signed 5-month token window"

# Missing signature fails
set +e
"$HERE/match-receipt-to-audit.py" \
  --receipt "$tmp/receipt.json" --audit "$tmp/audit-ok.json" \
  --policy-at-commit "$tmp/policy.json" 2>"$tmp/nosig.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "missing signature should fail"
ok "missing signature fails"

# September event must not match October receipt window
python3 - "$tmp/policy.json" "$tmp/audit-old.json" <<'PY'
import json, sys
pol = json.load(open(sys.argv[1]))
json.dump({"logs":[{
  "action":"UPDATE","eventTime":"2026-09-01T10:15:00Z","type":"CONFIG",
  "eventGroupID":"g-old","target":{"type":"TAILNET","name":"example.com","property":"ACL"},
  "new": pol
}]}, open(sys.argv[2],"w"))
PY
set +e
"$HERE/match-receipt-to-audit.py" \
  --receipt "$tmp/receipt.json" --audit "$tmp/audit-old.json" \
  --policy-at-commit "$tmp/policy.json" \
  --signature "$SIG" --allowed-signers "$tmp/allowed_signers" 2>"$tmp/old.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "out-of-window should fail"
ok "rejects out-of-window (September) event"

# Allow-list: {} / action-only / missing property refused
echo '[{}]' >"$tmp/allow-empty.json"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-ok.json" --allow-list "$tmp/allow-empty.json" 2>"$tmp/ae.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "empty allow rule should fail"
ok "rejects empty allow-list rule"

echo '[{"action":"UPDATE"}]' >"$tmp/allow-action.json"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-ok.json" --allow-list "$tmp/allow-action.json" 2>"$tmp/aa.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "action-only should fail"
ok "rejects action-only allow-list rule"

echo '[{"action":"UPDATE","target_type":"TAILNET"}]' >"$tmp/allow-noprop.json"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-ok.json" --allow-list "$tmp/allow-noprop.json" 2>"$tmp/anp.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "missing property should fail"
grep -qi 'property' "$tmp/anp.err" || fail "property message missing"
ok "rejects allow-list without property"

echo '[{"action":"UPDATE","target_type":"TAILNET","property":"ACL"}]' >"$tmp/allow-acl.json"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-ok.json" --allow-list "$tmp/allow-acl.json" 2>"$tmp/aacl.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "ACL property allow-list should fail"
grep -qi 'ACL\|policy-file\|never' "$tmp/aacl.err" || fail "ACL refuse message missing"
ok "refuses ACL/policy-file allow-list"

# --matched-event-id refused
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-ok.json" --matched-event-id 'x' 2>"$tmp/meid.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "--matched-event-id must be refused"
ok "refuses caller-passed --matched-event-id"

# (a) valid receipt silences normal policy update that keeps logstream grant unchanged
python3 - "$tmp/policy.json" "$tmp/audit-keep-ls.json" <<'PY'
import json,sys,copy
pol=json.load(open(sys.argv[1]))
pol2=copy.deepcopy(pol)
# Change unrelated grant but KEEP logstream grant identical
pol2["grants"]=list(pol["grants"])+[
  {"src":["tag:gateway"],"dst":["tag:workstation"],"ip":["tcp:443"]}
]
json.dump({"logs":[{
  "action":"UPDATE","eventTime":"2026-10-25T10:15:00Z","type":"CONFIG",
  "eventGroupID":"g-keep","target":{"type":"TAILNET","name":"example.com","property":"ACL"},
  "old": pol, "new": pol2,
}]}, open(sys.argv[2],"w"))
json.dump(pol2, open(sys.argv[1]+".new","w"))
PY
POLICY_KEEP="$(python3 -c "
import json,hashlib,sys
sys.path.insert(0,'$TS')
from hujson_util import canonical
print(hashlib.sha256(canonical(json.load(open('$tmp/policy.json.new'))).encode()).hexdigest())
")"
cat >"$tmp/receipt-keep.json" <<EOF
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "keep1",
  "policy_sha256": "${POLICY_KEEP}",
  "commit": "keepbeef",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-10-25T10:00:00Z",
  "token_expires_at": "2026-10-25T11:00:00Z",
  "operator": "samuel@arcforge.au"
}
EOF
sign_receipt "$tmp/receipt-keep.json" "$tmp/msg-keep.txt"
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-keep-ls.json" \
  --verified-receipt "$tmp/receipt-keep.json" \
  --signature "$tmp/msg-keep.txt.sig" \
  --allowed-signers "$tmp/allowed_signers" \
  --policy-at-commit "$tmp/policy.json.new"
ok "receipt silences normal apply that keeps logstream grant"

# (b) change to logstream grant alerts even with receipt
python3 - "$tmp/policy.json" "$tmp/audit-logstream.json" <<'PY'
import json,sys,copy
pol=json.load(open(sys.argv[1]))
pol2=copy.deepcopy(pol)
pol2["grants"]=[{"src":["tag:gateway"],"dst":["tag:workstation"],"ip":["tcp:22"]}]  # removed logstream
json.dump({"logs":[{
  "action":"UPDATE","eventTime":"2026-10-25T10:20:00Z","type":"CONFIG",
  "eventGroupID":"g-ls","target":{"type":"TAILNET","name":"example.com","property":"ACL"},
  "new": pol2, "old": pol,
}]}, open(sys.argv[2],"w"))
PY
POLICY_HASH2="$(python3 -c "
import json,hashlib,sys
sys.path.insert(0,'$TS')
from hujson_util import canonical
print(hashlib.sha256(canonical(json.load(open('$tmp/audit-logstream.json'))['logs'][0]['new']).encode()).hexdigest())
")"
cat >"$tmp/receipt-ls.json" <<EOF
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "ls1",
  "policy_sha256": "${POLICY_HASH2}",
  "commit": "cafebabe",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-10-25T10:00:00Z",
  "token_expires_at": "2026-10-25T11:00:00Z",
  "operator": "samuel@arcforge.au"
}
EOF
sign_receipt "$tmp/receipt-ls.json" "$tmp/msg-ls.txt"
python3 -c "import json; p=json.load(open('$tmp/audit-logstream.json')); json.dump(p['logs'][0]['new'], open('$tmp/policy-ls.json','w'))"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-logstream.json" \
  --verified-receipt "$tmp/receipt-ls.json" \
  --signature "$tmp/msg-ls.txt.sig" \
  --allowed-signers "$tmp/allowed_signers" \
  --policy-at-commit "$tmp/policy-ls.json" 2>"$tmp/ls.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "logstream grant change must still alert"
grep -qi 'logstream' "$tmp/ls.err" || fail "logstream change note missing"
ok "logstream grant change alerts even with receipt"

# Non-object target → exit 3
echo '[{"action":"UPDATE","eventTime":"t","target":"nope"}]' >"$tmp/bad-target.json"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/bad-target.json" 2>"$tmp/bt.err"
ec=$?
set -e
[[ "$ec" -eq 3 ]] || fail "non-object target want exit 3 got $ec"
ok "non-object target exit 3"

# Good policy fixture
"$HERE/test-relay-policy.py" --fixture "$tmp/policy.json" --require-logstream
ok "policy test OK with logstream@tailscale"

# autogroup:tagged as src
python3 - "$tmp/policy.json" "$tmp/pol-tagged-src.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["grants"].append({"src":["autogroup:tagged"],"dst":["prod-arc-ts-audit-relay"],"ip":["tcp:22"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
"$HERE/test-relay-policy.py" --fixture "$tmp/pol-tagged-src.json" 2>"$tmp/pts.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "tagged src should fail"
ok "catches autogroup:tagged as src (ssh/22)"

# CIDR destination
python3 - "$tmp/policy.json" "$tmp/pol-cidr.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["grants"].append({"src":["tag:gateway"],"dst":["100.64.0.0/10"],"ip":["tcp:443"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
"$HERE/test-relay-policy.py" --fixture "$tmp/pol-cidr.json" 2>"$tmp/pc.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "CIDR dst should fail"
ok "catches CIDR destination covering relay"

# /32 exact
python3 - "$tmp/policy.json" "$tmp/pol-32.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["grants"].append({"src":["tag:gateway"],"dst":["100.64.0.50/32"],"ip":["tcp:8088"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
"$HERE/test-relay-policy.py" --fixture "$tmp/pol-32.json"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "/32 dst should fail"
ok "catches 100.64.0.50/32 destination (8088)"

# monitoring host alias as src
python3 - "$tmp/policy.json" "$tmp/pol-mon.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["grants"].append({"src":["prod-monitoring"],"dst":["prod-arc-ts-audit-relay"],"ip":["tcp:8686"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
"$HERE/test-relay-policy.py" --fixture "$tmp/pol-mon.json"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "prod-monitoring src should fail"
ok "catches prod-monitoring host alias as src"

# monitoring IP as src
python3 - "$tmp/policy.json" "$tmp/pol-monip.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["grants"].append({"src":["100.106.211.104"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
"$HERE/test-relay-policy.py" --fixture "$tmp/pol-monip.json"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "monitoring IP src should fail"
ok "catches monitoring IP as src → 8088"

# Grafana committed host pin
cat >"$tmp/tok.env" <<'EOF'
GRAFANA_LOKI_USER=1
GRAFANA_LOKI_TOKEN=tok
GRAFANA_LOKI_SCOPES=logs:write
EOF
export ARCFORGE_R1_RECEIPT_PUSH_OK=1
export ARCFORGE_R1_HEARTBEAT_PUSH_OK=1
"$HERE/push-receipt-grafana" --receipt "$tmp/receipt.json" --signature "$SIG" \
  --token-file "$tmp/tok.env"
ok "push-receipt dry-run with committed Loki host"

set +e
"$HERE/push-receipt-grafana" --receipt "$tmp/receipt.json" --signature "$SIG" \
  --token-file "$tmp/tok.env" \
  --endpoint "https://logs-prod-012.grafana.net/loki/api/v1/push" 2>"$tmp/wronghost.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "wrong Loki host should fail"
grep -qi 'LOKI_HOST\|exactly match' "$tmp/wronghost.err" || fail "committed-host message missing"
ok "push-receipt pins committed LOKI_HOST"

set +e
"$HERE/push-receipt-grafana" --receipt "$tmp/receipt.json" --signature "$SIG" \
  --token-file "$tmp/tok.env" \
  --endpoint "https://user:pass@logs-prod-us-central1.grafana.net/loki/api/v1/push" 2>"$tmp/userinfo.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "userinfo in URL should fail"
grep -qi 'userinfo' "$tmp/userinfo.err" || fail "userinfo refuse message missing"
ok "refuses userinfo in Loki URL"

"$HERE/drift-job-heartbeat" --token-file "$tmp/tok.env" --stamp "$tmp/hb"
ok "drift-job-heartbeat dry-run"
"$HERE/relay-heartbeat" --token-file "$tmp/tok.env"
ok "relay-heartbeat dry-run"

# Grafana real provisioning format
[[ -f "$HERE/alerts/r1-absence-alerts.yaml" ]] || fail "missing r1-absence-alerts.yaml"
[[ -f "$HERE/alerts/r1-stream-vs-pull-alerts.yaml" ]] || fail "missing r1-stream-vs-pull-alerts.yaml"
grep -q 'apiVersion: 1' "$HERE/alerts/r1-absence-alerts.yaml" || fail "alerts not Grafana apiVersion:1"
grep -q 'groups:' "$HERE/alerts/r1-absence-alerts.yaml" || fail "alerts missing groups"
[[ -f "$HERE/systemd/r1-audit-poll.service" && -f "$HERE/systemd/r1-audit-poll.timer" ]] || fail "missing systemd units"
[[ -x "$HERE/run-audit-poll" || -f "$HERE/run-audit-poll" ]] || fail "missing run-audit-poll"
ok "Grafana provisioning alerts + systemd poll timer present (unprovisioned)"

# Docs wording — Premium as receipt fact
grep -qi 'receipt 8 Oct 2026' \
  "$HERE/../../docs/tailscale-r1-detection-relay.md" || fail "docs missing receipt 8 Oct 2026 fact"
grep -qi 'Premium - Self Serve' \
  "$HERE/../../docs/tailscale-r1-detection-relay.md" || fail "docs missing Premium - Self Serve"
grep -qi 'unverified' "$HERE/../../docs/tailscale-r1-detection-relay.md" || fail "docs missing unverified CF inventory"
grep -qi 'prod-monitoring fail' "$HERE/../../docs/tailscale-r1-detection-relay.md" || fail "docs missing prod-monitoring fails"
grep -qi 'logs:configuration:read' "$HERE/../../docs/tailscale-r1-detection-relay.md" || fail "docs missing Ark pull scope"
grep -qi 'operator-declared' "$HERE/push-receipt-grafana" || fail "push-receipt still says proof"
ok "docs: Premium from receipt + unverified CF + Ark pull + marker wording"

# IPv6 + [v6]:port logstream + openclaw-gateway as gateway source
python3 - "$tmp/policy.json" "$tmp/pol-v6.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["hosts"]["prod-arc-ts-audit-relay"]="100.64.0.50,fd7a:115c:a1e0::1"
p["grants"]=[
  {"src":["logstream@tailscale"],"dst":["[fd7a:115c:a1e0::1]:8088"],"ip":["tcp:8088"]},
  {"src":["tag:gateway"],"dst":["tag:workstation"],"ip":["tcp:22"]},
]
json.dump(p, open(sys.argv[2],"w"))
PY
"$HERE/test-relay-policy.py" --fixture "$tmp/pol-v6.json" --require-logstream
ok "logstream [v6]:port grant accepted; dual-stack relay hosts"

python3 - "$tmp/pol-v6.json" "$tmp/pol-ocg.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["grants"].append({"src":["tag:openclaw-gateway"],"dst":["prod-arc-ts-audit-relay"],"ip":["tcp:22"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
"$HERE/test-relay-policy.py" --fixture "$tmp/pol-ocg.json" 2>/dev/null
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "openclaw-gateway src should fail"
ok "treats tag:openclaw-gateway as gateway-capable src"

# Ark pull + reconcile offline
python3 - "$tmp/fake_audit_port" <<'PY' &
import json, sys, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
port_file = sys.argv[1]
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        n=int(self.headers.get("Content-Length","0"))
        body=self.rfile.read(n).decode()
        form=urllib.parse.parse_qs(body)
        if form.get("client_id",[""])[0]!="audit-client":
            self.send_response(400); self.end_headers(); return
        self.send_response(200); self.send_header("Content-Type","application/json"); self.end_headers()
        self.wfile.write(b'{"access_token":"aud-tok","token_type":"Bearer","expires_in":3600,"scope":"logs:configuration:read"}')
    def do_GET(self):
        if self.headers.get("Authorization")!="Bearer aud-tok":
            self.send_response(401); self.end_headers(); return
        if "/logging/configuration" not in self.path:
            self.send_error(404); return
        payload={"version":"1","logs":[
          {"action":"UPDATE","eventTime":"2026-10-25T10:15:00Z","eventGroupID":"g1",
           "target":{"type":"TAILNET","name":"example.com","property":"ACL"}}
        ]}
        data=json.dumps(payload).encode()
        self.send_response(200); self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)
httpd=HTTPServer(("127.0.0.1",0),H)
open(port_file,"w").write(str(httpd.server_address[1]))
threading.Thread(target=httpd.serve_forever,daemon=True).start()
import time
while True: time.sleep(3600)
PY
FAKE_PID=$!
for _ in $(seq 1 50); do [[ -s "$tmp/fake_audit_port" ]] && break; sleep 0.05; done
FAKE_PORT="$(cat "$tmp/fake_audit_port")"
cat >"$tmp/audit-creds.env" <<EOF
DRILL=1
TAILSCALE_OAUTH_CLIENT_ID=audit-client
TAILSCALE_OAUTH_CLIENT_SECRET=audit-secret
TAILSCALE_TAILNET=example.com
TAILSCALE_BASE_URL=http://127.0.0.1:${FAKE_PORT}
EOF
"$HERE/poll-config-audit.py" --creds "$tmp/audit-creds.env" --out "$tmp/pull.json" \
  --drill --start 2026-10-25T10:00:00Z --end 2026-10-25T11:00:00Z \
  --heartbeat-json "$tmp/poll-hb.json"
[[ -f "$tmp/pull.json" ]] || fail "poll missing out"
grep -q 'logs:configuration:read' "$tmp/poll-hb.json" || fail "poll heartbeat missing scope"
ok "poll-config-audit dry-run against fake API"

# Stream missing the pull event → reconcile alerts
echo '{"logs":[]}' >"$tmp/stream-empty.json"
set +e
"$HERE/reconcile-stream-vs-pull.py" --pull "$tmp/pull.json" --stream "$tmp/stream-empty.json" 2>"$tmp/rec.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "reconcile should alert on gap"
ok "reconcile-stream-vs-pull alerts on missing stream events"

cp "$tmp/pull.json" "$tmp/stream-full.json"
"$HERE/reconcile-stream-vs-pull.py" --pull "$tmp/pull.json" --stream "$tmp/stream-full.json"
ok "reconcile-stream-vs-pull OK when stream complete"

kill "$FAKE_PID" 2>/dev/null || true
FAKE_PID=

echo "test-r1-offline: ALL PASS ($pass cases) — live enable/provision NOT DONE"
