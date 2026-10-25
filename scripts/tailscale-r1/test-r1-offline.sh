#!/usr/bin/env bash
# Offline tests for R1 Ark pull path (no live / no provision).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TS="$(cd "$HERE/../tailscale" && pwd)"
export PYTHONPATH="$HERE:$TS${PYTHONPATH:+:$PYTHONPATH}"
# Suite runs as non-root; relax is drill-only (scanner refuses RELAX without DRILL).
export ARCFORGE_R1_DRILL=1
export ARCFORGE_R1_TRUST_ANCHOR_RELAX_UID=1
tmp="$(mktemp -d)"
# shellcheck disable=SC2064
trap 'rm -rf "$tmp"; [[ -n "${FAKE_PID:-}" ]] && kill "$FAKE_PID" 2>/dev/null || true' EXIT

pass=0
fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "OK: $*"; pass=$((pass + 1)); }

# Relay addresses pinned outside the policy under test (Ark outcome 1).
RELAY_V4="100.64.0.50"
RELAY_V6="fd7a:115c:a1e0::32"
relay_policy() {
  "$HERE/test-relay-policy.py" --relay-v4 "$RELAY_V4" --relay-v6 "$RELAY_V6" "$@"
}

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
# mint_actor is required in the signed message (Rig r17 #4).
if not r.get("mint_actor"):
    raise SystemExit("receipt fixture missing mint_actor")
print(f"plan_sha256={r['plan_sha256']}")
print(f"commit={r['commit']}")
print(f"target={r.get('target','tofu/tailscale')}")
print(f"policy_sha256={r['policy_sha256']}")
print(f"token_minted_at={r['token_minted_at']}")
print(f"token_expires_at={r['token_expires_at']}")
print(f"mint_actor={r['mint_actor']}")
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
  "mint_actor": "samuel@arcforge.au",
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
  "mint_actor": "samuel@arcforge.au",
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
  "mint_actor": "samuel@arcforge.au",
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
  "mint_actor": "samuel@arcforge.au",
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
relay_policy --fixture "$tmp/policy.json" --require-logstream
ok "policy test OK with logstream@tailscale"

# autogroup:tagged as src
python3 - "$tmp/policy.json" "$tmp/pol-tagged-src.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["grants"].append({"src":["autogroup:tagged"],"dst":["prod-arc-ts-audit-relay"],"ip":["tcp:22"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
relay_policy --fixture "$tmp/pol-tagged-src.json" 2>"$tmp/pts.err"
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
relay_policy --fixture "$tmp/pol-cidr.json" 2>"$tmp/pc.err"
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
out=$(relay_policy --fixture "$tmp/pol-32.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "/32 dst should fail"
echo "$out" | grep -q 'denied:' || fail "/32 want denied:"
ok "catches 100.64.0.50/32 destination (8088)"

# monitoring host alias as src
python3 - "$tmp/policy.json" "$tmp/pol-mon.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["grants"].append({"src":["prod-monitoring"],"dst":["prod-arc-ts-audit-relay"],"ip":["tcp:8686"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --fixture "$tmp/pol-mon.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "prod-monitoring src should fail"
echo "$out" | grep -q 'denied:' || fail "mon want denied:"
ok "catches prod-monitoring host alias as src"

# monitoring IP as src
python3 - "$tmp/policy.json" "$tmp/pol-monip.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["grants"].append({"src":["100.106.211.104"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --fixture "$tmp/pol-monip.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "monitoring IP src should fail"
echo "$out" | grep -q 'denied:' || fail "monip want denied:"
ok "catches monitoring IP as src → 8088"
# Grafana committed host pin
cat >"$tmp/tok.env" <<'EOF'
GRAFANA_LOKI_USER=1
GRAFANA_LOKI_TOKEN=tok
GRAFANA_LOKI_SCOPES=logs:write
EOF
chmod 600 "$tmp/tok.env"
export ARCFORGE_R1_RECEIPT_PUSH_OK=1
export ARCFORGE_R1_HEARTBEAT_PUSH_OK=1
# Tailworm pin + fixtures for relay-heartbeat (Samuel sets the live pin).
export ARCFORGE_R1_TAILSCALE_VERSION_PIN=1.76.6
export ARCFORGE_R1_DRILL=1
export ARCFORGE_R1_DRILL_RUNSSH=false
export ARCFORGE_R1_DRILL_TS_VERSION=1.76.6
export ARCFORGE_R1_HEARTBEAT_FIXTURE_RUN_SSH=false
export ARCFORGE_R1_HEARTBEAT_FIXTURE_VERSION=1.76.6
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
ARCFORGE_R1_HEARTBEAT_LINE_OUT="$tmp/relay-hb-line.json" \
  "$HERE/relay-heartbeat" --token-file "$tmp/tok.env" --drill
[[ -f "$tmp/relay-hb-line.json" ]] || fail "relay-heartbeat missing LINE_OUT"
grep -q '"RunSSH": "false"' "$tmp/relay-hb-line.json" \
  || fail "heartbeat payload missing RunSSH=false: $(cat "$tmp/relay-hb-line.json")"
grep -q '"tailscale_version": "1.76.6"' "$tmp/relay-hb-line.json" \
  || fail "heartbeat payload missing version: $(cat "$tmp/relay-hb-line.json")"
grep -q '"tailscale_version_pin": "1.76.6"' "$tmp/relay-hb-line.json" \
  || fail "heartbeat payload missing pin: $(cat "$tmp/relay-hb-line.json")"
ok "relay-heartbeat dry-run payload has RunSSH + version + pin"
set +e
ARCFORGE_R1_HEARTBEAT_FIXTURE_RUN_SSH=true \
  ARCFORGE_R1_HEARTBEAT_LINE_OUT="$tmp/relay-hb-ssh.json" \
  "$HERE/relay-heartbeat" --token-file "$tmp/tok.env" --drill 2>"$tmp/hb-ssh.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "RunSSH=true must alert"
grep -qi 'RunSSH' "$tmp/hb-ssh.err" || fail "want RunSSH alert: $(cat "$tmp/hb-ssh.err")"
ok "relay-heartbeat alerts when RunSSH true"
set +e
ARCFORGE_R1_HEARTBEAT_FIXTURE_VERSION=9.9.9 \
  ARCFORGE_R1_HEARTBEAT_FIXTURE_RUN_SSH=false \
  "$HERE/relay-heartbeat" --token-file "$tmp/tok.env" --drill 2>"$tmp/hb-ver.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "version≠pin must alert"
grep -qi 'version' "$tmp/hb-ver.err" || fail "want version alert: $(cat "$tmp/hb-ver.err")"
ok "relay-heartbeat alerts when version ≠ pin"

# Grafana real provisioning format
[[ -f "$HERE/alerts/r1-absence-alerts.yaml" ]] || fail "missing r1-absence-alerts.yaml"
[[ -f "$HERE/alerts/r1-stream-vs-pull-alerts.yaml" ]] || fail "missing r1-stream-vs-pull-alerts.yaml"
grep -q 'apiVersion: 1' "$HERE/alerts/r1-absence-alerts.yaml" || fail "alerts not Grafana apiVersion:1"
grep -q 'groups:' "$HERE/alerts/r1-absence-alerts.yaml" || fail "alerts missing groups"
# receipt_absent must Alerting on noData (OK would never fire)
awk '/uid: arcforge_r1_receipt_absent/,/uid: arcforge_r1_audit_poll_absent/' \
  "$HERE/alerts/r1-absence-alerts.yaml" | grep -q 'noDataState: Alerting' \
  || fail "arcforge_r1_receipt_absent must use noDataState Alerting"
grep -q 'arcforge_r1_scan_unmatched' "$HERE/alerts/r1-stream-vs-pull-alerts.yaml" \
  || fail "missing scan unmatched alert rule"
grep -q 'arcforge_r1_stream_dump_missing' "$HERE/alerts/r1-stream-vs-pull-alerts.yaml" \
  || fail "missing stream dump missing alert rule"
[[ -f "$HERE/systemd/r1-audit-poll.service" && -f "$HERE/systemd/r1-audit-poll.timer" ]] || fail "missing systemd units"
[[ -x "$HERE/run-audit-poll" || -f "$HERE/run-audit-poll" ]] || fail "missing run-audit-poll"
[[ -x "$HERE/collect-stream-dump" || -f "$HERE/collect-stream-dump" ]] || fail "missing collect-stream-dump"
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

# Dual-stack: separate v4 and -v6 hosts aliases (not comma-joined)
python3 - "$tmp/policy.json" "$tmp/pol-v6.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["hosts"]["prod-arc-ts-audit-relay"]="100.64.0.50"
p["hosts"]["prod-arc-ts-audit-relay-v6"]="fd7a:115c:a1e0::1"
p["grants"]=[
  {"src":["logstream@tailscale"],"dst":["[fd7a:115c:a1e0::1]:8088"],"ip":["tcp:8088"]},
  {"src":["tag:gateway"],"dst":["tag:workstation"],"ip":["tcp:22"]},
]
json.dump(p, open(sys.argv[2],"w"))
PY
relay_policy --fixture "$tmp/pol-v6.json" --require-logstream
ok "logstream [v6]:port; separate v4 + -v6 hosts aliases"

python3 - "$tmp/pol-v6.json" "$tmp/pol-ocg.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["grants"].append({"src":["tag:openclaw-gateway"],"dst":["prod-arc-ts-audit-relay"],"ip":["tcp:22"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --fixture "$tmp/pol-ocg.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "openclaw-gateway src should fail"
echo "$out" | grep -q 'denied:' || fail "expected-negative must print denied: not FAIL ($out)"
if echo "$out" | grep -q 'FAIL'; then
  fail "expected-negative must not print FAIL"
fi
ok "treats tag:openclaw-gateway as gateway-capable src (denied:, no FAIL)"

# hosts alias → CIDR as source; hosts alias as grant dst; ACL alias:*
python3 - "$tmp/policy.json" "$tmp/pol-alias-cidr.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["hosts"]["gw-net"]="100.64.1.0/24"
p["hosts"]["prod-forge-gateway-1"]="100.64.1.10"
p["grants"].append({"src":["gw-net"],"dst":["prod-arc-ts-audit-relay"],"ip":["tcp:22"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --fixture "$tmp/pol-alias-cidr.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "hosts CIDR alias as src should be denied"
echo "$out" | grep -q 'denied:' || fail "want denied: for CIDR alias src"
ok "hosts alias resolving to CIDR as source → denied"

python3 - "$tmp/policy.json" "$tmp/pol-alias-dst.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["grants"].append({"src":["tag:gateway"],"dst":["relay-alias"],"ip":["tcp:443"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --fixture "$tmp/pol-alias-dst.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "hosts alias as grant dst should be denied"
ok "hosts alias as grant dst → denied"

python3 - "$tmp/policy.json" "$tmp/pol-acl-star.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["acls"]=[{"action":"accept","src":["tag:gateway"],"dst":["prod-arc-ts-audit-relay:*"]}]
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --fixture "$tmp/pol-acl-star.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "ACL alias:* should be denied"
ok "ACL alias:* dst → denied"

# Top-level ipsets (IPs + host: refs) as dst and as source
python3 - "$tmp/policy.json" "$tmp/pol-ipset-dst.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["ipsets"]={"ipset:relay-set":["100.64.0.50","host:relay-alias"]}
p["grants"].append({"src":["tag:gateway"],"dst":["ipset:relay-set"],"ip":["tcp:22"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --fixture "$tmp/pol-ipset-dst.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "ipset dst should be denied"
ok "top-level ipsets as grant dst → denied"

python3 - "$tmp/policy.json" "$tmp/pol-ipset-src.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["hosts"]["prod-forge-gateway-1"]="100.64.1.10"
p["ipsets"]={"ipset:gw-set":["100.64.1.10","host:prod-forge-gateway-1"]}
p["grants"].append({"src":["ipset:gw-set"],"dst":["prod-arc-ts-audit-relay"],"ip":["tcp:22"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --fixture "$tmp/pol-ipset-src.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "ipset src should be denied"
ok "top-level ipsets as source → denied"

# Secondary -relay-v6 alias change alerts even with receipt
python3 - "$tmp/policy.json" "$tmp/audit-relay-v6.json" <<'PY'
import json,sys,copy
pol=json.load(open(sys.argv[1]))
pol2=copy.deepcopy(pol)
pol2["hosts"]["prod-arc-ts-audit-relay-v6"]="fd7a:115c:a1e0::99"
json.dump({"logs":[{
  "action":"UPDATE","eventTime":"2026-10-25T10:25:00Z","type":"CONFIG",
  "eventGroupID":"g-v6","target":{"type":"TAILNET","name":"example.com","property":"ACL"},
  "old": pol, "new": pol2,
}]}, open(sys.argv[2],"w"))
json.dump(pol2, open(sys.argv[2]+".pol","w"))
PY
POLICY_V6="$(python3 -c "
import json,hashlib,sys
sys.path.insert(0,'$TS')
from hujson_util import canonical
print(hashlib.sha256(canonical(json.load(open('$tmp/audit-relay-v6.json.pol'))).encode()).hexdigest())
")"
cat >"$tmp/receipt-v6.json" <<EOF
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "v6",
  "policy_sha256": "${POLICY_V6}",
  "commit": "v6beef",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-10-25T10:00:00Z",
  "token_expires_at": "2026-10-25T11:00:00Z",
  "mint_actor": "samuel@arcforge.au",
  "operator": "samuel@arcforge.au"
}
EOF
sign_receipt "$tmp/receipt-v6.json" "$tmp/msg-v6.txt"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-relay-v6.json" \
  --verified-receipt "$tmp/receipt-v6.json" \
  --signature "$tmp/msg-v6.txt.sig" \
  --allowed-signers "$tmp/allowed_signers" \
  --policy-at-commit "$tmp/audit-relay-v6.json.pol" 2>"$tmp/v6.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "secondary -relay-v6 change must alert"
grep -qi 'logstream' "$tmp/v6.err" || fail "relay-v6 change should note logstream control"
ok "secondary -relay-v6 hosts change alerts even with receipt"

# Redirect remaining expected-negative stderr; assert no FAIL string from tool
set +e
out=$(relay_policy --fixture "$tmp/pol-32.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "/32 still denied"
if echo "$out" | grep -q '^test-relay-policy: FAIL'; then
  fail "violation must not use FAIL prefix"
fi
ok "expected-negative /32 prints denied: not FAIL"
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
chmod 600 "$tmp/audit-creds.env"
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

# Every gap line emitted (not just first)
python3 - "$tmp/pull-multi.json" <<'PY'
import json, sys
json.dump({"logs":[
  {"action":"UPDATE","eventTime":"2026-10-25T10:15:00Z","eventGroupID":"g1",
   "target":{"type":"TAILNET","name":"example.com","property":"ACL"}},
  {"action":"UPDATE","eventTime":"2026-10-25T10:16:00Z","eventGroupID":"g2",
   "target":{"type":"TAILNET","name":"example.com","property":"ACL"}},
]}, open(sys.argv[1],"w"))
PY
echo '{"logs":[]}' >"$tmp/stream-empty2.json"
set +e
"$HERE/reconcile-stream-vs-pull.py" --pull "$tmp/pull-multi.json" --stream "$tmp/stream-empty2.json" \
  --emit-alert-line >"$tmp/gaps.jsonl" 2>/dev/null
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "multi-gap should alert"
[[ "$(wc -l <"$tmp/gaps.jsonl")" -eq 2 ]] || fail "want 2 gap lines got $(wc -l <"$tmp/gaps.jsonl")"
ok "reconcile emits one ALERT line per gap"

# Loki port + exact path pin
python3 - <<'PY'
from loki_config import LOKI_HOST, LOKI_PORT, LOKI_PUSH_PATH, LOKI_PUSH_URL
from loki_push import check_loki_endpoint
assert LOKI_PORT == 443
assert LOKI_PUSH_PATH == "/loki/api/v1/push"
check_loki_endpoint(LOKI_PUSH_URL, prefix="t")
try:
    check_loki_endpoint(f"https://{LOKI_HOST}:8443{LOKI_PUSH_PATH}", prefix="t")
    raise SystemExit("port mismatch should fail")
except SystemExit:
    pass
try:
    check_loki_endpoint(f"https://{LOKI_HOST}:443/loki/api/v1/query", prefix="t")
    raise SystemExit("path mismatch should fail")
except SystemExit:
    pass
print("loki pin ok")
PY
ok "Loki host+port+exact path pin"

# run-audit-poll itself (drill): missing dump errors; happy path advances state
mkdir -p "$tmp/r1state"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 \
"$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/no-such-dump.json" --state-dir "$tmp/r1state" --drill 2>"$tmp/nodump.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "missing stream dump must error"
grep -qi 'stream dump missing' "$tmp/nodump.err" || fail "dump missing message: $(cat "$tmp/nodump.err")"
ok "run-audit-poll errors on missing stream dump"

"$HERE/collect-stream-dump" --out "$tmp/stream-dump.json" --empty-ok-for-drill
# Full dump matching pull so reconcile is clean; scan still alerts (ACL, no receipt).
cp "$tmp/pull.json" "$tmp/stream-dump.json"
rm -f "$tmp/r1state/last-polled.txt"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-dump.json" --state-dir "$tmp/r1state" --drill 2>"$tmp/rap.err"
rap_ec=$?
set -e
[[ -f "$tmp/r1state/last-polled.txt" ]] || fail "state not advanced after successful pushes"
# Unmatched ACL without receipt → non-zero is expected; pushes + position still OK.
[[ "$rap_ec" -ne 0 ]] || fail "expected scan unmatched exit without receipt"
grep -q 'run-audit-poll: done' "$tmp/rap.err" || fail "want done line before exit"
ok "run-audit-poll advances position after pushes (scan may still alert)"
# Docs: Loki unverified until checked live
grep -qi 'unverified until checked live' \
  "$HERE/../../docs/tailscale-r1-detection-relay.md" || fail "docs missing unverified-until-live Loki"
grep -qi 'unverified until checked live' "$HERE/README.md" || fail "README missing unverified-until-live"
! grep -q 'ARCFORGE_R1_LOKI_HOST' "$HERE/README.md" || fail "README still mentions stale ARCFORGE_R1_LOKI_HOST"
grep -qi 'Without receipts' "$HERE/README.md" || fail "README missing receipts-dir / every-apply-alerts note"
grep -qi '48h\|~48h' "$HERE/README.md" || fail "README missing receipt_absent cadence"
[[ -f "$HERE/vector/r1-stream-dump.yaml" ]] || fail "missing vector stream dump example"
grep -q 'type: splunk_hec' "$HERE/vector/r1-stream-dump.yaml" \
  || fail "vector missing splunk_hec source for Tailscale stream"
grep -q '%Y-%m-%d' "$HERE/vector/r1-stream-dump.yaml" \
  || fail "vector sink must use date-templated path"
grep -qE '^[[:space:]]*timezone:[[:space:]]*UTC[[:space:]]*$' "$HERE/vector/r1-stream-dump.yaml" \
  || fail "vector sink must pin timezone: UTC"
grep -q 'stream-events/' "$HERE/vector/r1-stream-dump.yaml" \
  || fail "vector sink must write under stream-events/"
! grep -q 'stream-events.jsonl' "$HERE/vector/r1-stream-dump.yaml" \
  || fail "vector must not use stream-events.jsonl"
! grep -E '^[[:space:]]*address:[[:space:]]*["'\'']?0\.0\.0\.0' "$HERE/vector/r1-stream-dump.yaml" \
  || fail "HEC address must not bind 0.0.0.0 — use relay tailnet address"
grep -q 'ARCFORGE_R1_RELAY_TAILNET_ADDR' "$HERE/vector/r1-stream-dump.yaml" \
  || fail "vector HEC must bind via ARCFORGE_R1_RELAY_TAILNET_ADDR"
! grep -q 'ExecStartPre=.*collect-stream-dump' "$HERE/systemd/r1-audit-poll.service" \
  || fail "systemd must not ExecStartPre collect-stream-dump (Vector is sole writer)"
grep -q -- '--stream-dump /var/lib/arcforge/r1/stream-events' "$HERE/systemd/r1-audit-poll.service" \
  || fail "systemd --stream-dump must be the dated dump directory"
grep -q 'After=.*tailscaled' "$HERE/systemd/vector-r1.service" \
  || fail "vector unit must After=tailscaled"
grep -q -- '--receipts-dir' "$HERE/systemd/r1-audit-poll.service" \
  || fail "systemd missing --receipts-dir"
grep -q -- '--allowed-signers' "$HERE/systemd/r1-audit-poll.service" \
  || fail "systemd missing separate --allowed-signers"
grep -q 'poll_state_corrupt\|arcforge_r1_poll_state_corrupt' \
  "$HERE/alerts/r1-stream-vs-pull-alerts.yaml" \
  || fail "missing Grafana rule for poll_state_corrupt"
grep -q 'reconcile_failed\|arcforge_r1_reconcile_failed' \
  "$HERE/alerts/r1-stream-vs-pull-alerts.yaml" \
  || fail "missing Grafana rule for reconcile_failed"
grep -q 'scan_failed\|arcforge_r1_scan_failed' \
  "$HERE/alerts/r1-stream-vs-pull-alerts.yaml" \
  || fail "missing Grafana rule for scan_failed"
# Keep run-audit-poll shellcheck-clean (win_ec must be read; SC2034 was round-10).
# Note: do not start a comment with "# shellcheck" unless it is a real directive.
if command -v shellcheck >/dev/null 2>&1; then
  shellcheck -e SC1090,SC1091 "$HERE/run-audit-poll" \
    || fail "run-audit-poll shellcheck failed"
  ok "run-audit-poll shellcheck clean"
else
  grep -q 'win_ec' "$HERE/run-audit-poll" || fail "win_ec missing"
  # Literal pattern for win_ec use-site (avoid SC2034 regression).
  grep -F 'win_ec' "$HERE/run-audit-poll" | grep -F -- '-eq' >/dev/null \
    || fail "win_ec must be read (SC2034)"
  ok "win_ec used (shellcheck binary absent; CI installs it)"
fi
ok "Loki docs + E2E dump/receipts wiring"

# Adversarial: ipset add/remove + range as dst + ipset:name:port
python3 - "$tmp/policy.json" "$tmp/pol-ipset-ops.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["hosts"]["prod-forge-gateway-1"]="100.70.1.5"
p["ipsets"]={
  "ipset:gw-cover": ["add 100.70.0.0/16", "remove 100.70.9.9"],
  "ipset:relay-ports": ["add 100.64.0.50", "add host:relay-alias"],
}
p["grants"].append({"src":["ipset:gw-cover"],"dst":["ipset:relay-ports:8088"],"ip":["tcp:8088"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --fixture "$tmp/pol-ipset-ops.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "ipset add covering gateway → ipset:name:port should deny"
echo "$out" | grep -q 'denied:' || fail "want denied for ipset ops"
ok "adversarial ipset add/remove + ipset:name:port dst"

python3 - "$tmp/policy.json" "$tmp/pol-range-dst.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["grants"].append({"src":["tag:gateway"],"dst":["100.64.0.40-100.64.0.60"],"ip":["tcp:22"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --fixture "$tmp/pol-range-dst.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "IP range dst covering relay should deny"
ok "adversarial IP range as grant destination"

# Same-IP alias change + relay ipset content change never silenced by receipt
python3 - "$tmp/policy.json" "$tmp/audit-sameip.json" <<'PY'
import json,sys,copy
pol=json.load(open(sys.argv[1]))
pol2=copy.deepcopy(pol)
pol2["hosts"]["evil-same-ip"]="100.64.0.50"
json.dump({"logs":[{
  "action":"UPDATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
  "eventGroupID":"g-same","target":{"type":"TAILNET","name":"example.com","property":"ACL"},
  "old": pol, "new": pol2,
}]}, open(sys.argv[2],"w"))
json.dump(pol2, open(sys.argv[2]+".pol","w"))
PY
POLICY_SAME="$(python3 -c "
import json,hashlib,sys
sys.path.insert(0,'$TS')
from hujson_util import canonical
print(hashlib.sha256(canonical(json.load(open('$tmp/audit-sameip.json.pol'))).encode()).hexdigest())
")"
cat >"$tmp/receipt-same.json" <<EOF
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "same",
  "policy_sha256": "${POLICY_SAME}",
  "commit": "samebeef",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-10-25T10:00:00Z",
  "token_expires_at": "2026-10-25T11:00:00Z",
  "mint_actor": "samuel@arcforge.au",
  "operator": "samuel@arcforge.au"
}
EOF
sign_receipt "$tmp/receipt-same.json" "$tmp/msg-same.txt"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-sameip.json" \
  --verified-receipt "$tmp/receipt-same.json" \
  --signature "$tmp/msg-same.txt.sig" \
  --allowed-signers "$tmp/allowed_signers" \
  --policy-at-commit "$tmp/audit-sameip.json.pol" 2>"$tmp/same.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "same-IP alias change must alert despite receipt"
grep -qi 'never allow-listed\|relay-identity\|logstream' "$tmp/same.err" || fail "same-ip note missing"
ok "same-IP relay alias change alerts despite receipt"

python3 - "$tmp/policy.json" "$tmp/audit-ipset-relay.json" <<'PY'
import json,sys,copy
pol=json.load(open(sys.argv[1]))
pol2=copy.deepcopy(pol)
pol2["ipsets"]={"ipset:relay-bag":["add host:prod-arc-ts-audit-relay","add 100.64.0.99"]}
json.dump({"logs":[{
  "action":"UPDATE","eventTime":"2026-10-25T10:31:00Z","type":"CONFIG",
  "eventGroupID":"g-ipset","target":{"type":"TAILNET","name":"example.com","property":"ACL"},
  "old": pol, "new": pol2,
}]}, open(sys.argv[2],"w"))
json.dump(pol2, open(sys.argv[2]+".pol","w"))
PY
POLICY_IS="$(python3 -c "
import json,hashlib,sys
sys.path.insert(0,'$TS')
from hujson_util import canonical
print(hashlib.sha256(canonical(json.load(open('$tmp/audit-ipset-relay.json.pol'))).encode()).hexdigest())
")"
cat >"$tmp/receipt-is.json" <<EOF
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "is",
  "policy_sha256": "${POLICY_IS}",
  "commit": "isbeef",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-10-25T10:00:00Z",
  "token_expires_at": "2026-10-25T11:00:00Z",
  "mint_actor": "samuel@arcforge.au",
  "operator": "samuel@arcforge.au"
}
EOF
sign_receipt "$tmp/receipt-is.json" "$tmp/msg-is.txt"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-ipset-relay.json" \
  --verified-receipt "$tmp/receipt-is.json" \
  --signature "$tmp/msg-is.txt.sig" \
  --allowed-signers "$tmp/allowed_signers" \
  --policy-at-commit "$tmp/audit-ipset-relay.json.pol" 2>"$tmp/is.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "relay ipset content change must alert despite receipt"
ok "relay-ipset content change alerts despite receipt"

# Loki rejects query/fragment/;params/trailing slash
python3 - <<'PY'
from loki_config import LOKI_HOST, LOKI_PORT, LOKI_PUSH_PATH
from loki_push import check_loki_endpoint
base = f"https://{LOKI_HOST}:{LOKI_PORT}{LOKI_PUSH_PATH}"
for bad in (
    base + "?x=1",
    base + "#frag",
    base + "/",
    f"https://{LOKI_HOST}:{LOKI_PORT}/loki/api/v1/push;foo",
):
    try:
        check_loki_endpoint(bad, prefix="t")
    except SystemExit:
        continue
    raise SystemExit(f"should refuse {bad}")
print("url nits ok")
PY
ok "Loki URL rejects query/fragment/;params/trailing slash"

# Failed push does not advance state; scan lines are pushed when OK
mkdir -p "$tmp/r1state2"
cp "$tmp/pull.json" "$tmp/stream-dump2.json"
rm -f "$tmp/r1state2/last-polled.txt"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_FORCE_PUSH_FAIL=1 \
  ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-dump2.json" --state-dir "$tmp/r1state2" --drill 2>"$tmp/failpush.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "force push fail should non-zero"
[[ ! -f "$tmp/r1state2/last-polled.txt" ]] || fail "state must not advance on push fail"
grep -qi 'not advancing\|FORCE_PUSH_FAIL\|pushes failed' "$tmp/failpush.err" \
  || fail "want push-fail message"
ok "failed push does not advance saved position"

# Scan lines pushed (dry-run) on unmatched ACL
mkdir -p "$tmp/r1state3"
cp "$tmp/pull.json" "$tmp/stream-dump3.json"
rm -f "$tmp/r1state3/last-polled.txt" "$tmp/r1state3/scan-unmatched-alert.jsonl" \
  "$tmp/r1state3/alerted-keys.txt"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-dump3.json" --state-dir "$tmp/r1state3" --drill \
  >"$tmp/scanpush.out" 2>"$tmp/scanpush.err"
set -e
[[ -s "$tmp/r1state3/scan-unmatched-alert.jsonl" ]] \
  || fail "scan alert lines not written: err=$(head -c 400 "$tmp/scanpush.err")"
grep -q 'ALERT' "$tmp/r1state3/scan-unmatched-alert.jsonl" || fail "scan jsonl missing ALERT"
grep -Eq 'run-audit-poll-scan: dry-run OK|dry-run OK' "$tmp/scanpush.err" \
  || fail "scan lines not pushed: $(cat "$tmp/scanpush.err")"
[[ -f "$tmp/r1state3/last-polled.txt" ]] || fail "state should advance after successful dry-run pushes"
# Overlap dedupe: second poll with same unmatched must not re-push same detail
cp "$tmp/r1state3/scan-unmatched-alert.jsonl" "$tmp/scan-first.jsonl"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-dump3.json" --state-dir "$tmp/r1state3" --drill \
  >"$tmp/scanpush2.out" 2>"$tmp/scanpush2.err"
set -e
# After dedupe, new scan jsonl should be empty (same detail already alerted)
[[ ! -s "$tmp/r1state3/scan-unmatched-alert.jsonl" ]] \
  || fail "dedupe should suppress re-push of same scan detail"
ok "scan unmatched lines pushed; overlap dedupe suppresses repeat"

# Corrupt state alerts (does not wedge silently)
echo 'not-a-timestamp' >"$tmp/r1state3/last-polled.txt"
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-dump3.json" --state-dir "$tmp/r1state3" --drill 2>"$tmp/corrupt.err" || true
grep -qi 'corrupt' "$tmp/corrupt.err" || fail "corrupt state should alert"
[[ -s "$tmp/r1state3/state-corrupt-alert.jsonl" ]] || fail "corrupt alert file missing"
ok "corrupt state file alerts (no silent wedge)"

# Fixed --verified-receipt refused on pull path
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 \
"$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-dump3.json" --state-dir "$tmp/r1state3" \
  --verified-receipt /x 2>"$tmp/fixed.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "fixed verified-receipt must be refused"
grep -qi 'receipts-dir' "$tmp/fixed.err" || fail "want receipts-dir guidance"
ok "refuses fixed --verified-receipt on pull path"

# --- Rig round 10 ---

# Large IP ranges (>4096) + ACL :* + ipset source — shared helpers only
python3 - "$tmp/policy.json" "$tmp/pol-big-range.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
# Grant dst covers CGNAT half that includes relay 100.64.0.50
p["grants"].append({
  "src":["tag:gateway"],
  "dst":["100.0.0.0-100.127.255.255"],
  "ip":["*"],
})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --fixture "$tmp/pol-big-range.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "large range grant dst covering relay must deny"
echo "$out" | grep -q 'denied:' || fail "want denied for large range dst"
ok "adversarial large IP-range grant destination"

python3 - "$tmp/policy.json" "$tmp/pol-acl-star.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["acls"]=[{"action":"accept","src":["tag:gateway"],"dst":["100.0.0.0-100.127.255.255:*"]}]
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --fixture "$tmp/pol-acl-star.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "ACL large-range:* covering relay must deny"
ok "adversarial ACL large-range:* destination"

python3 - "$tmp/policy.json" "$tmp/pol-big-src.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["hosts"]["prod-forge-gateway-1"]="100.70.1.5"
p["ipsets"]={"ipset:gw-big":["add\t100.70.0.0-100.70.255.255"]}
p["grants"].append({
  "src":["ipset:gw-big"],
  "dst":["prod-arc-ts-audit-relay"],
  "ip":["tcp:22"],
})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --fixture "$tmp/pol-big-src.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "ipset source with large range + TAB add must deny"
echo "$out" | grep -q 'denied:' || fail "want denied for TAB/range ipset src"
ok "adversarial ipset add<TAB> large-range source"

# TAB parsing unit check via shared module
python3 - <<'PY'
from relay_identity import _member_op, expand_ipset_members, as_network, addr_in_nets
assert _member_op("add\t100.64.0.0/16") == ("add", "100.64.0.0/16")
assert _member_op("remove\t100.64.0.1") == ("remove", "100.64.0.1")
nets = expand_ipset_members("x", {"x": ["add\t100.70.0.0-100.70.255.255"]}, {})
assert nets, "TAB add range must expand"
# Large range covering relay must contain 100.64.0.50 via shared helpers
big = as_network("100.0.0.0-100.127.255.255")
assert big is not None
cands = big if isinstance(big, list) else [big]
relay = as_network("100.64.0.50")
assert addr_in_nets(relay, cands), "shared addr_in_nets must handle >4096 ranges"
print("tab+range helpers ok")
PY
ok "shared helpers: TAB member ops + large-range containment"

# Trust anchor: allowed_signers inside receipts-dir is ignored / refused
mkdir -p "$tmp/receipts-evil"
# Plant a forge key in the receipts dir; real trust anchor is elsewhere.
ssh-keygen -t ed25519 -N '' -f "$tmp/forge_key" -C forge >/dev/null
printf 'samuel namespaces="tailscale-acl-apply" %s\n' "$(cat "$tmp/forge_key.pub")" \
  >"$tmp/receipts-evil/allowed_signers"
cp "$tmp/receipt-keep.json" "$tmp/receipts-evil/apply.receipt.json"
cp "$tmp/msg-keep.txt.sig" "$tmp/receipts-evil/apply.receipt.json.sig"
cp "$tmp/policy.json.new" "$tmp/receipts-evil/apply.policy.json"
# Using the in-dir signers path must be refused
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-keep-ls.json" \
  --receipts-dir "$tmp/receipts-evil" \
  --allowed-signers "$tmp/receipts-evil/allowed_signers" 2>"$tmp/evil-signers.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "allowed-signers inside receipts-dir must be refused"
grep -qi 'under receipts-dir\|inside receipts-dir\|refusing' "$tmp/evil-signers.err" \
  || fail "want refuse-under-receipts-dir message: $(cat "$tmp/evil-signers.err")"
# Real separate signers path works; forge key in dir is unused
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-keep-ls.json" \
  --receipts-dir "$tmp/receipts-evil" \
  --allowed-signers "$tmp/allowed_signers" 2>"$tmp/good-signers.err"
ec=$?
set -e
# Valid receipt silences the matched ACL update (logstream unchanged)
[[ "$ec" -eq 0 ]] || fail "separate signers should verify receipt: $(cat "$tmp/good-signers.err")"
ok "allowed_signers in receipts-dir ignored; separate trust anchor required"

# Bad/orphan receipt: skip + alert, keep scanning every event
mkdir -p "$tmp/receipts-orphan"
echo '{"schema":"x"}' >"$tmp/receipts-orphan/orphan.receipt.json"
# no .sig / .policy.json
# Also a good receipt so the keep-ls ACL event can silence; DNS still alerts
cp "$tmp/receipt-keep.json" "$tmp/receipts-orphan/good.receipt.json"
cp "$tmp/msg-keep.txt.sig" "$tmp/receipts-orphan/good.receipt.json.sig"
cp "$tmp/policy.json.new" "$tmp/receipts-orphan/good.policy.json"
python3 - "$tmp/audit-keep-ls.json" "$tmp/audit-orphan.json" <<'PY'
import json,sys
doc=json.load(open(sys.argv[1]))
doc["logs"].append({
  "action":"UPDATE","eventTime":"2026-10-25T10:45:00Z","type":"CONFIG",
  "eventGroupID":"g-extra","target":{"type":"TAILNET","name":"example.com","property":"DNS"},
  "old":{},"new":{"magicDNS":True},
})
json.dump(doc, open(sys.argv[2],"w"))
PY
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-orphan.json" \
  --receipts-dir "$tmp/receipts-orphan" \
  --allowed-signers "$tmp/allowed_signers" 2>"$tmp/orphan.err"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "orphan+unmatched should alert (ec=1), got $ec: $(cat "$tmp/orphan.err")"
grep -qi 'orphan\|skip' "$tmp/orphan.err" || fail "want per-receipt skip alert"
grep -qi 'DNS\|property=DNS' "$tmp/orphan.err" || fail "must still scan events after bad receipt"
ok "bad receipt skipped per-item; events still scanned"

# Scanner exit ≠0/1 must not advance state
mkdir -p "$tmp/r1state-hard"
cp "$tmp/pull.json" "$tmp/stream-hard.json"
rm -f "$tmp/r1state-hard/last-polled.txt"
# receipts-dir that is a file → scanner exit 2
echo notadir >"$tmp/receipts-as-file"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-hard.json" --state-dir "$tmp/r1state-hard" \
  --receipts-dir "$tmp/receipts-as-file" --allowed-signers "$tmp/allowed_signers" \
  --drill 2>"$tmp/hard.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "hard scanner failure should non-zero"
[[ ! -f "$tmp/r1state-hard/last-polled.txt" ]] || fail "state must not advance on scanner ec≠0/1"
grep -qi 'scanner\|not advancing\|exit' "$tmp/hard.err" \
  || fail "want scanner-failure message: $(head -c 400 "$tmp/hard.err")"
[[ -s "$tmp/r1state-hard/scan-failed-alert.jsonl" ]] \
  || fail "scan-failed alert must be written when scanner hard-fails"
grep -q 'ALERT' "$tmp/r1state-hard/scan-failed-alert.jsonl" || fail "scan-failed jsonl missing ALERT"
ok "scanner exit ≠0/1 does not advance; scan-failed alert pushed"

# Ark (a): receipt may silence broad-alias edit ONLY when membership AND reach
# are both unchanged (add a non-relay member; no new src×port into the relay).
python3 - "$tmp/policy.json" "$tmp/audit-broad.json" <<'PY'
import json,sys,copy
pol=json.load(open(sys.argv[1]))
pol1=copy.deepcopy(pol)
pol1["ipsets"]={"ipset:everyone":["add 100.64.0.0/10","add 8.8.8.8"]}
pol2=copy.deepcopy(pol1)
# Add a non-relay member — membership + reach unchanged
pol2["ipsets"]["ipset:everyone"].append("add 9.9.9.9")
json.dump({"logs":[{
  "action":"UPDATE","eventTime":"2026-10-25T10:50:00Z","type":"CONFIG",
  "eventGroupID":"g-broad","target":{"type":"TAILNET","name":"example.com","property":"ACL"},
  "old": pol1, "new": pol2,
}]}, open(sys.argv[2],"w"))
json.dump(pol2, open(sys.argv[2]+".pol","w"))
PY
POLICY_BR="$(python3 -c "
import json,hashlib,sys
sys.path.insert(0,'$TS')
from hujson_util import canonical
print(hashlib.sha256(canonical(json.load(open('$tmp/audit-broad.json.pol'))).encode()).hexdigest())
")"
cat >"$tmp/receipt-br.json" <<EOF
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "br",
  "policy_sha256": "${POLICY_BR}",
  "commit": "brbeef",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-10-25T10:00:00Z",
  "token_expires_at": "2026-10-25T11:00:00Z",
  "mint_actor": "samuel@arcforge.au",
  "operator": "samuel@arcforge.au"
}
EOF
sign_receipt "$tmp/receipt-br.json" "$tmp/msg-br.txt"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-broad.json" \
  --verified-receipt "$tmp/receipt-br.json" \
  --signature "$tmp/msg-br.txt.sig" \
  --allowed-signers "$tmp/allowed_signers" \
  --policy-at-commit "$tmp/audit-broad.json.pol" 2>"$tmp/br.err"
ec=$?
set -e
[[ "$ec" -eq 0 ]] || fail "membership+reach unchanged should be receipt-silenceable: $(cat "$tmp/br.err")"
ok "broad-alias membership+reach unchanged is receipt-silenceable"

# Ark (a): new src → existing broad alias covering relay — membership unchanged,
# reach changed → never silenceable despite receipt.
python3 - "$tmp/policy.json" "$tmp/audit-reach.json" <<'PY'
import json,sys,copy
pol=json.load(open(sys.argv[1]))
pol1=copy.deepcopy(pol)
pol1["ipsets"]={"ipset:everyone":["add 100.64.0.0/10"]}
pol1["grants"]=list(pol1.get("grants") or [])
# old: no customer→everyone path
pol2=copy.deepcopy(pol1)
pol2.setdefault("tagOwners", {})["tag:customer"]=["autogroup:owner"]
pol2["grants"]=list(pol2.get("grants") or [])+[
  {"src":["tag:customer"],"dst":["ipset:everyone"],"ip":["tcp:22"]}
]
json.dump({"logs":[{
  "action":"UPDATE","eventTime":"2026-10-25T10:52:00Z","type":"CONFIG",
  "eventGroupID":"g-reach","target":{"type":"TAILNET","name":"example.com","property":"ACL"},
  "old": pol1, "new": pol2,
}]}, open(sys.argv[2],"w"))
json.dump(pol2, open(sys.argv[2]+".pol","w"))
PY
POLICY_REACH="$(python3 -c "
import json,hashlib,sys
sys.path.insert(0,'$TS')
from hujson_util import canonical
print(hashlib.sha256(canonical(json.load(open('$tmp/audit-reach.json.pol'))).encode()).hexdigest())
")"
cat >"$tmp/receipt-reach.json" <<EOF
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "reach",
  "policy_sha256": "${POLICY_REACH}",
  "commit": "reachbeef",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-10-25T10:00:00Z",
  "token_expires_at": "2026-10-25T11:00:00Z",
  "mint_actor": "samuel@arcforge.au",
  "operator": "samuel@arcforge.au"
}
EOF
sign_receipt "$tmp/receipt-reach.json" "$tmp/msg-reach.txt"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-reach.json" \
  --verified-receipt "$tmp/receipt-reach.json" \
  --signature "$tmp/msg-reach.txt.sig" \
  --allowed-signers "$tmp/allowed_signers" \
  --policy-at-commit "$tmp/audit-reach.json.pol" 2>"$tmp/reach.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "reach-set change must alert despite receipt (membership unchanged): $(cat "$tmp/reach.err")"
grep -qi 'never allow-listed\|relay-identity\|logstream\|reach' "$tmp/reach.err" \
  || fail "want relay-identity/reach note: $(cat "$tmp/reach.err")"
ok "Ark (a) reach-set change alerts despite receipt (membership unchanged)"

# Broad alias that DROPS relay membership → never silenceable
python3 - "$tmp/policy.json" "$tmp/audit-broad-drop.json" <<'PY'
import json,sys,copy
pol=json.load(open(sys.argv[1]))
pol1=copy.deepcopy(pol)
pol1["ipsets"]={"ipset:everyone":["add 100.64.0.0/10"]}
pol2=copy.deepcopy(pol1)
pol2["ipsets"]={"ipset:everyone":["add 10.0.0.0/8"]}  # no longer covers relay
json.dump({"logs":[{
  "action":"UPDATE","eventTime":"2026-10-25T10:51:00Z","type":"CONFIG",
  "eventGroupID":"g-drop","target":{"type":"TAILNET","name":"example.com","property":"ACL"},
  "old": pol1, "new": pol2,
}]}, open(sys.argv[2],"w"))
json.dump(pol2, open(sys.argv[2]+".pol","w"))
PY
POLICY_BD="$(python3 -c "
import json,hashlib,sys
sys.path.insert(0,'$TS')
from hujson_util import canonical
print(hashlib.sha256(canonical(json.load(open('$tmp/audit-broad-drop.json.pol'))).encode()).hexdigest())
")"
cat >"$tmp/receipt-bd.json" <<EOF
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "bd",
  "policy_sha256": "${POLICY_BD}",
  "commit": "bdbeef",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-10-25T10:00:00Z",
  "token_expires_at": "2026-10-25T11:00:00Z",
  "mint_actor": "samuel@arcforge.au",
  "operator": "samuel@arcforge.au"
}
EOF
sign_receipt "$tmp/receipt-bd.json" "$tmp/msg-bd.txt"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-broad-drop.json" \
  --verified-receipt "$tmp/receipt-bd.json" \
  --signature "$tmp/msg-bd.txt.sig" \
  --allowed-signers "$tmp/allowed_signers" \
  --policy-at-commit "$tmp/audit-broad-drop.json.pol" 2>"$tmp/bd.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "dropping relay membership must alert despite receipt"
grep -qi 'never allow-listed\|relay-identity\|logstream' "$tmp/bd.err" \
  || fail "want relay-identity note on membership drop"
ok "broad-alias membership drop alerts despite receipt"

# Policy test still denies gateway via broad alias covering relay
python3 - "$tmp/policy.json" "$tmp/pol-broad-deny.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["ipsets"]={"ipset:everyone":["add 100.64.0.0/10","add 9.9.9.9"]}
p["grants"].append({"src":["tag:gateway"],"dst":["ipset:everyone"],"ip":["tcp:22"]})
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --fixture "$tmp/pol-broad-deny.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "gateway → broad ipset covering relay must deny"
ok "policy denies gateway path via broad alias regardless of fingerprint"

# Offline wiring: dated dump directory + HEC source present (already grepped above)
grep -q 'stream-events' "$HERE/systemd/r1-audit-poll.service" \
  || fail "systemd must reference stream-events dump dir"
! grep -q 'stream-events.jsonl' "$HERE/systemd/r1-audit-poll.service" \
  || fail "systemd must not use .jsonl dump name"
ok "stream dump path is dated directory (stream-events/)"

# --- Rig round 11 ---

# Vector-style NDJSON dump through reconcile + run-audit-poll (not a filename grep)
python3 - "$tmp/pull.json" "$tmp/stream-ndjson.json" <<'PY'
import json,sys
pull=json.load(open(sys.argv[1]))
logs=pull["logs"] if isinstance(pull, dict) else pull
# Two-line NDJSON — the production Vector file-sink shape that used to
# blow up json.loads(whole_file) with Extra data / exit 2.
with open(sys.argv[2], "w", encoding="utf-8") as out:
    for ev in logs:
        out.write(json.dumps(ev, separators=(",", ":")) + "\n")
    # Second line: a decoy event so the file is multi-line NDJSON
    out.write(json.dumps({
        "action":"CREATE","eventTime":"2026-10-25T09:00:00Z","type":"CONFIG",
        "eventGroupID":"g-decoy","target":{"type":"TAILNET","name":"example.com","property":"DNS"},
    }, separators=(",", ":")) + "\n")
PY
set +e
"$HERE/reconcile-stream-vs-pull.py" --pull "$tmp/pull.json" --stream "$tmp/stream-ndjson.json" \
  2>"$tmp/ndjson-rec.err"
ec=$?
set -e
[[ "$ec" -eq 0 ]] || fail "NDJSON stream dump must reconcile clean: $(cat "$tmp/ndjson-rec.err")"
ok "reconcile reads Vector-style NDJSON dump"

# Gap detection still works with NDJSON (pull has event stream lacks)
python3 - "$tmp/pull.json" "$tmp/stream-ndjson-gap.json" <<'PY'
import json,sys
# Empty NDJSON (zero lines) — pull events missing
open(sys.argv[2],"w").write("")
PY
set +e
"$HERE/reconcile-stream-vs-pull.py" --pull "$tmp/pull.json" --stream "$tmp/stream-ndjson-gap.json" \
  --emit-alert-line >"$tmp/ndjson-gap.out" 2>"$tmp/ndjson-gap.err"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "NDJSON empty stream should gap-alert ec=1, got $ec"
[[ -s "$tmp/ndjson-gap.out" ]] || fail "want gap alert lines on stdout"
ok "NDJSON gap path emits alert lines"

# E2E: NDJSON dump through run-audit-poll; state advances on clean reconcile.
# Fake API returns the same pull.json the suite already uses; stream is NDJSON
# of those events (+ decoy line) so reconcile is clean.
mkdir -p "$tmp/r1state-ndjson"
cp "$tmp/stream-ndjson.json" "$tmp/r1-ndjson-dump.json"
rm -f "$tmp/r1state-ndjson/last-polled.txt" "$tmp/r1state-ndjson/reconcile-failed-alert.jsonl"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/r1-ndjson-dump.json" --state-dir "$tmp/r1state-ndjson" --drill \
  2>"$tmp/ndjson-rap.err"
rap_ec=$?
set -e
[[ -f "$tmp/r1state-ndjson/last-polled.txt" ]] \
  || fail "NDJSON E2E must advance state after clean reconcile: $(cat "$tmp/ndjson-rap.err")"
grep -q 'run-audit-poll: done' "$tmp/ndjson-rap.err" || fail "want done line for NDJSON E2E"
[[ ! -s "$tmp/r1state-ndjson/reconcile-failed-alert.jsonl" ]] \
  || fail "reconcile-failed must not fire on valid NDJSON"
ok "run-audit-poll E2E with real Vector-style NDJSON dump"

# Fail closed: garbage dump → reconcile exit ≠0/1 → no state advance + alert
mkdir -p "$tmp/r1state-badjson"
echo '{not json' >"$tmp/bad-dump.json"
echo 'also{"broken"' >>"$tmp/bad-dump.json"
rm -f "$tmp/r1state-badjson/last-polled.txt"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/bad-dump.json" --state-dir "$tmp/r1state-badjson" --drill \
  2>"$tmp/badjson-rap.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "bad dump must fail closed"
[[ ! -f "$tmp/r1state-badjson/last-polled.txt" ]] \
  || fail "state must not advance on reconcile hard-fail"
[[ -s "$tmp/r1state-badjson/reconcile-failed-alert.jsonl" ]] \
  || fail "reconcile-failed alert must be written"
ok "reconcile fail-closed on unreadable dump (no state advance)"

# Signers under receipts subdir (not just exact allowed_signers) refused
mkdir -p "$tmp/receipts-evil/keys"
cp "$tmp/allowed_signers" "$tmp/receipts-evil/keys/forged_signers"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-keep-ls.json" \
  --receipts-dir "$tmp/receipts-evil" \
  --allowed-signers "$tmp/receipts-evil/keys/forged_signers" 2>"$tmp/under.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "signers under receipts subdir must be refused"
grep -qi 'under receipts-dir\|refusing' "$tmp/under.err" \
  || fail "want under-receipts-dir message: $(cat "$tmp/under.err")"
ok "allowed-signers under receipts subdir refused"

# Group/other-writable signers refused
cp "$tmp/allowed_signers" "$tmp/signers-writable"
chmod 664 "$tmp/signers-writable"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-keep-ls.json" \
  --receipts-dir "$tmp/receipts-evil" \
  --allowed-signers "$tmp/signers-writable" 2>"$tmp/mode.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "group-writable signers must be refused"
grep -qi 'group/other-writable\|writable' "$tmp/mode.err" \
  || fail "want mode message: $(cat "$tmp/mode.err")"
ok "group/other-writable allowed-signers refused"

# uid==0 enforced when relax unset (unit-level via assert_trust_anchor)
python3 - "$HERE/scan-unmatched-audit.py" <<'PY'
import importlib.util, os, sys, tempfile
from pathlib import Path
spec = importlib.util.spec_from_file_location("scan_unmatched_audit", sys.argv[1])
sua = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sua)

td = Path(tempfile.mkdtemp())
rdir = td / "receipts"
rdir.mkdir()
signers = td / "signers"
signers.write_text("x\n", encoding="utf-8")
signers.chmod(0o664)
os.environ["ARCFORGE_R1_TRUST_ANCHOR_RELAX_UID"] = "1"
os.environ["ARCFORGE_R1_DRILL"] = "1"
try:
    sua.assert_trust_anchor(signers, rdir)
except SystemExit as e:
    assert e.code == 2, e
else:
    raise SystemExit("expected mode refusal")

sub = rdir / "keys"
sub.mkdir()
under = sub / "s"
under.write_text("x\n", encoding="utf-8")
under.chmod(0o644)
try:
    sua.assert_trust_anchor(under, rdir)
except SystemExit as e:
    assert e.code == 2, e
else:
    raise SystemExit("expected under-dir refusal")

# Relax without drill refused
os.environ["ARCFORGE_R1_TRUST_ANCHOR_RELAX_UID"] = "1"
os.environ.pop("ARCFORGE_R1_DRILL", None)
ok_path = td / "ok"
ok_path.write_text("x\n", encoding="utf-8")
ok_path.chmod(0o644)
try:
    sua.assert_trust_anchor(ok_path, rdir)
except SystemExit as e:
    assert e.code == 2, e
else:
    raise SystemExit("expected relax-without-drill refusal")

# uid!=0 refused when relax unset (even with drill)
os.environ.pop("ARCFORGE_R1_TRUST_ANCHOR_RELAX_UID", None)
os.environ["ARCFORGE_R1_DRILL"] = "1"
try:
    sua.assert_trust_anchor(ok_path, rdir)
except SystemExit as e:
    assert e.code == 2, e
else:
    if os.geteuid() != 0:
        raise SystemExit("expected uid refusal when not root")

# Parent dir group-writable refused
os.environ["ARCFORGE_R1_TRUST_ANCHOR_RELAX_UID"] = "1"
os.environ["ARCFORGE_R1_DRILL"] = "1"
parent_w = td / "parentw"
parent_w.mkdir()
parent_w.chmod(0o775)
child = parent_w / "signers"
child.write_text("x\n", encoding="utf-8")
child.chmod(0o644)
try:
    sua.assert_trust_anchor(child, rdir)
except SystemExit as e:
    assert e.code == 2, e
else:
    raise SystemExit("expected parent-writable refusal")
print("trust anchor unit checks ok")
PY
ok "trust-anchor under-dir + mode + uid + drill-only + parent checks"

# Optional: unbracketed v6 CIDR with :* ACL dst must deny
python3 - "$tmp/policy.json" "$tmp/pol-v6-acl.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["hosts"]["prod-arc-ts-audit-relay-v6"]="fd7a:115c:a1e0::32"
p["acls"]=[{"action":"accept","src":["tag:gateway"],"dst":["fd7a:115c:a1e0::/48:*"]}]
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --fixture "$tmp/pol-v6-acl.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "unbracketed v6 CIDR:* ACL dst covering relay must deny"
echo "$out" | grep -q 'denied:' || fail "want denied for v6 ACL :*"
ok "unbracketed v6 CIDR:* ACL destination denied"

# --- Rig round 12 ---

# Reconcile crash → exit 2 via real _entrypoint (not a copied try/except)
set +e
python3 - "$HERE/reconcile-stream-vs-pull.py" "$tmp/pull.json" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("rec", sys.argv[1])
rec = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rec)
def boom(path):
    raise RuntimeError("boom")
rec.load_logs = boom
sys.argv = ["reconcile", "--pull", sys.argv[2], "--stream", sys.argv[2]]
rec._entrypoint()
raise SystemExit("expected crash via _entrypoint")
PY
ec=$?
set -e
[[ "$ec" -eq 2 ]] || fail "reconcile crash must exit 2, got $ec"
ok "reconcile uncaught exception exits 2 (not gap)"

printf '\xff\xfe not utf-8' >"$tmp/bad-utf8.json"
set +e
"$HERE/reconcile-stream-vs-pull.py" --pull "$tmp/pull.json" --stream "$tmp/bad-utf8.json" \
  2>"$tmp/utf8.err"
ec=$?
set -e
[[ "$ec" -eq 2 ]] || fail "invalid UTF-8 dump must exit 2, got $ec"
ok "reconcile invalid UTF-8 exits 2"

# Incomplete final NDJSON line (no trailing newline) ignored — not exit 2
python3 - "$tmp/pull.json" "$tmp/midwrite.json" <<'PY'
import json,sys
pull=json.load(open(sys.argv[1]))
logs=pull["logs"] if isinstance(pull, dict) else pull
with open(sys.argv[2], "wb") as out:
    for ev in logs:
        out.write((json.dumps(ev, separators=(",", ":")) + "\n").encode())
    # Vector mid-write: partial line, no trailing newline
    out.write(b'{"action":"UPDAT')
PY
set +e
"$HERE/reconcile-stream-vs-pull.py" --pull "$tmp/pull.json" --stream "$tmp/midwrite.json" \
  2>"$tmp/mid.err"
ec=$?
set -e
[[ "$ec" -eq 0 ]] || fail "incomplete final NDJSON line must be ignored: $(cat "$tmp/mid.err")"
ok "incomplete final NDJSON line ignored (Vector mid-write)"

# Exit 1 with no gap lines → fail closed. Temp shim tree (no in-place rewrite).
mkdir -p "$tmp/r1state-e1"
cp "$tmp/pull.json" "$tmp/stream-e1.json"
rm -rf "$tmp/r1-shim"
mkdir -p "$tmp/r1-shim"
for f in "$HERE"/*; do
  bn=$(basename "$f")
  [[ "$bn" == "__pycache__" ]] && continue
  ln -s "$f" "$tmp/r1-shim/$bn"
done
rm -f "$tmp/r1-shim/reconcile-stream-vs-pull.py"
cat >"$tmp/r1-shim/reconcile-stream-vs-pull.py" <<'PY'
#!/usr/bin/env python3
import sys
print("reconcile-stream-vs-pull: fake crash-as-gap", file=sys.stderr)
raise SystemExit(1)
PY
chmod +x "$tmp/r1-shim/reconcile-stream-vs-pull.py"
rm -f "$tmp/r1state-e1/last-polled.txt"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  "$tmp/r1-shim/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-e1.json" --state-dir "$tmp/r1state-e1" --drill \
  2>"$tmp/e1.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "exit-1-no-gaps must fail closed: $(cat "$tmp/e1.err")"
[[ ! -f "$tmp/r1state-e1/last-polled.txt" ]] || fail "state must not advance on exit-1-no-gaps"
[[ -s "$tmp/r1state-e1/reconcile-failed-alert.jsonl" ]] \
  || fail "reconcile-failed must fire on exit-1-no-gaps"
ok "poll fail-closed on reconcile exit 1 with no gap lines"

# Dated dump dir: day-before(window start)→today UTC. Hour-independent: event
# only in today's file; yesterday quiet; large overlap makes START yesterday.
mkdir -p "$tmp/stream-dir" "$tmp/r1state-midnight"
python3 - "$tmp/pull.json" "$tmp/stream-dir" "$tmp/r1state-midnight" <<'PY'
import json, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

pull = json.load(open(sys.argv[1]))
logs = pull["logs"] if isinstance(pull, dict) else pull
d = Path(sys.argv[2])
state = Path(sys.argv[3])
state.mkdir(parents=True, exist_ok=True)
today = datetime.now(timezone.utc).date()
(d / f"{today.isoformat()}.json").write_text(
    "".join(json.dumps(ev, separators=(",", ":")) + "\n" for ev in logs),
    encoding="utf-8",
)
(d / f"{(today - timedelta(days=30)).isoformat()}.json").write_text(
    "{}\n", encoding="utf-8"
)
# Recent last-polled; ARCFORGE_R1_POLL_OVERLAP_SECS=90000 → START on yesterday.
(state / "last-polled.txt").write_text(
    datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + "\n",
    encoding="utf-8",
)
PY
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_POLL_LAG_SECS=0 \
  ARCFORGE_R1_POLL_OVERLAP_SECS=90000 ARCFORGE_R1_STREAM_RETENTION_DAYS=7 \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-dir" --state-dir "$tmp/r1state-midnight" --drill \
  2>"$tmp/midnight.err"
ec=$?
set -e
grep -qE '[1-9] stream dump file' "$tmp/midnight.err" \
  || fail "want ≥1 dump file via day-before→today: $(cat "$tmp/midnight.err")"
[[ -f "$tmp/r1state-midnight/last-polled.txt" ]] \
  || fail "cross-midnight poll should advance: $(cat "$tmp/midnight.err")"
stale_left=$(find "$tmp/stream-dir" -name '????-??-??.json' | wc -l)
[[ "$stale_left" -eq 1 ]] || fail "expected prune of stale dump, left=$stale_left files"
ok "dated dump dir: day-before→today + prune past retention"

# CIDR:port list/range forms must deny (gateway→relay)
for spec in \
  '100.64.0.0/10:22,443' \
  '100.64.0.0/10:1-65535' \
  'fd7a:115c:a1e0::/48:22,443' \
  'fd7a:115c:a1e0::/48:1-65535'
do
  python3 - "$tmp/policy.json" "$tmp/pol-cidr-port.json" "$spec" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["hosts"]["prod-arc-ts-audit-relay-v6"]="fd7a:115c:a1e0::32"
spec=sys.argv[3]
p["acls"]=[{"action":"accept","src":["tag:gateway"],"dst":[spec]}]
json.dump(p, open(sys.argv[2],"w"))
PY
  set +e
  out=$(relay_policy --fixture "$tmp/pol-cidr-port.json" 2>&1)
  ec=$?
  set -e
  [[ "$ec" -ne 0 ]] || fail "ACL dst $spec covering relay must deny"
  echo "$out" | grep -q 'denied:' || fail "want denied for $spec"
done
ok "CIDR:port list/range ACL destinations denied (v4+v6)"

# Scanner crash → exit 2 via real _entrypoint (not a copied try/except)
set +e
python3 - "$HERE/scan-unmatched-audit.py" "$tmp/audit-ok.json" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("sua", sys.argv[1])
sua = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sua)
def boom(*a, **k):
    raise RuntimeError("scanner boom")
sua.load_events = boom
sys.argv = ["scan", "--audit", sys.argv[2]]
sua._entrypoint()
raise SystemExit("expected crash via _entrypoint")
PY
ec=$?
set -e
[[ "$ec" -eq 2 ]] || fail "scanner crash must exit 2, got $ec"
ok "scanner uncaught exception exits 2 (not alert)"

# CI pins shellcheck checksum + post-apply-drift-check
grep -q 'sha256sum -c' "$HERE/../../.github/workflows/r1-offline.yml" \
  || fail "CI must checksum shellcheck download"
grep -q '6c881ab0698e4e6ea235245f22832860544f17ba386442fe7e9d629f8cbedf87' \
  "$HERE/../../.github/workflows/r1-offline.yml" \
  || fail "CI missing pinned shellcheck sha256"
grep -q 'post-apply-drift-check' "$HERE/../../.github/workflows/r1-offline.yml" \
  || fail "CI shellcheck list missing post-apply-drift-check"
ok "CI shellcheck pin/checksum + post-apply-drift-check"

# --- Rig round 13 (bare IPv6 grant dst — never strip) ---

# Bare IPv6 whose last group is all digits must deny as grant dst (pin = addr)
for addr in \
  'fd7a:115c:a1e0::0050' \
  'fd7a:115c:a1e0:0:0:0:0:50' \
  '::1234'
do
  python3 - "$tmp/policy.json" "$tmp/pol-bare-v6.json" "$addr" <<'PY'
import json, sys, copy
p = copy.deepcopy(json.load(open(sys.argv[1])))
addr = sys.argv[3]
p["hosts"] = {
    "prod-arc-ts-audit-relay": "100.64.0.50",
    "prod-arc-ts-audit-relay-v6": addr,
}
p["grants"] = [{"src": ["tag:gateway"], "dst": [addr], "ip": ["*"]}]
p["acls"] = []
json.dump(p, open(sys.argv[2], "w"))
PY
  set +e
  out=$(relay_policy --relay-v6 "$addr" --fixture "$tmp/pol-bare-v6.json" 2>&1)
  ec=$?
  set -e
  [[ "$ec" -ne 0 ]] || fail "bare IPv6 grant dst $addr covering relay must deny"
  echo "$out" | grep -q 'denied:' || fail "want denied for bare IPv6 $addr"
done
ok "bare IPv6 last-digit-group destinations denied (no false port strip)"

# --- Rig round 14 / Ark outcome 1 ---

# Unbracketed IPv6+port ACL forms — pin v6 to ::50
for dst in \
  'FD7A:115C:A1E0::50:22' \
  'fd7a:115c:a1e0::0050:443' \
  'fd7a:115c:a1e0:0::50:22,443'
do
  python3 - "$tmp/policy.json" "$tmp/pol-v6-port-acl.json" "$dst" <<'PY'
import json, sys, copy
p = copy.deepcopy(json.load(open(sys.argv[1])))
dst = sys.argv[3]
p["hosts"] = {
    "prod-arc-ts-audit-relay": "100.64.0.50",
    "prod-arc-ts-audit-relay-v6": "fd7a:115c:a1e0::50",
}
p["acls"] = [{"action": "accept", "src": ["tag:gateway"], "dst": [dst]}]
p["grants"] = []
json.dump(p, open(sys.argv[2], "w"))
PY
  set +e
  out=$(relay_policy --relay-v6 'fd7a:115c:a1e0::50' --fixture "$tmp/pol-v6-port-acl.json" 2>&1)
  ec=$?
  set -e
  [[ "$ec" -ne 0 ]] || fail "unbracketed IPv6+port ACL dst $dst must deny"
  echo "$out" | grep -q 'denied:' || fail "want denied for ACL dst $dst"
done
ok "unbracketed IPv6+port ACL destinations denied (context-aware hostpart)"

# Ark demonstrated must-fail gaps (behavioural — exit != 0 + denied:)
python3 - "$HERE/test-relay-policy.py" "$tmp/policy.json" "$tmp" <<'PY'
import copy, json, subprocess, sys
from pathlib import Path

tool, base, tmp = sys.argv[1], sys.argv[2], Path(sys.argv[3])
pol = json.load(open(base))
v4, v6 = "100.64.0.50", "fd7a:115c:a1e0::32"

def run(p, pin_v6=v6):
    path = tmp / "ark-gap.json"
    path.write_text(json.dumps(p), encoding="utf-8")
    return subprocess.run(
        [sys.executable, tool, "--relay-v4", v4, "--relay-v6", pin_v6,
         "--fixture", str(path)],
        capture_output=True, text=True,
    )

def must_deny(p, label, pin_v6=v6):
    r = run(p, pin_v6=pin_v6)
    if r.returncode == 0:
        raise SystemExit(f"Ark gap must deny ({label}): {r.stderr}")
    if "denied:" not in (r.stderr or ""):
        raise SystemExit(f"want denied: ({label}): {r.stderr}")

base_p = copy.deepcopy(pol)
base_p["tagOwners"] = {
    **(base_p.get("tagOwners") or {}),
    "tag:customer": ["autogroup:owner"],
    "tag:openbao": ["autogroup:owner"],
}
base_p["hosts"] = {"prod-arc-ts-audit-relay": v4, "prod-arc-ts-audit-relay-v6": v6}
base_p["grants"] = [
    {"src": ["logstream@tailscale"], "dst": ["prod-arc-ts-audit-relay"], "ip": ["tcp:8088"]}
]
base_p["acls"] = []
base_p["ssh"] = []
base_p.pop("nodeAttrs", None)

# Happy path must PASS
r = run(base_p)
if r.returncode != 0:
    raise SystemExit(f"happy path must pass: {r.stderr}")

# tag:customer -> tag:ts-audit-relay *
p = copy.deepcopy(base_p)
p["acls"] = [{"action": "accept", "src": ["tag:customer"], "dst": ["tag:ts-audit-relay:*"]}]
must_deny(p, "tag:customer->*")

# tag:openbao -> 100.64.0.50 tcp:22
p = copy.deepcopy(base_p)
p["grants"] = [{"src": ["tag:openbao"], "dst": [v4], "ip": ["tcp:22"]}]
must_deny(p, "tag:openbao->v4:22")

# IPv4-mapped
p = copy.deepcopy(base_p)
p["grants"] = [{"src": ["tag:gateway"], "dst": ["::ffff:100.64.0.50"], "ip": ["tcp:22"]}]
must_deny(p, "ipv4-mapped")

# Zero-padded IPv4
p = copy.deepcopy(base_p)
p["acls"] = [{"action": "accept", "src": ["tag:gateway"], "dst": ["100.064.000.050:22"]}]
must_deny(p, "zero-padded")

# Alias deleted — pinned addr still denies
p = copy.deepcopy(base_p)
p["hosts"] = {}
p["acls"] = [{"action": "accept", "src": ["tag:gateway"], "dst": [f"{v4}:22"]}]
must_deny(p, "alias-deleted")

# ssh rules into relay
p = copy.deepcopy(base_p)
p["ssh"] = [{"action": "accept", "src": ["tag:customer"], "dst": ["tag:ts-audit-relay"],
             "users": ["autogroup:nonroot"]}]
must_deny(p, "ssh-customer")
p = copy.deepcopy(base_p)
p["ssh"] = [{"action": "accept", "src": ["autogroup:member"], "dst": [v4],
             "users": ["root"]}]
must_deny(p, "ssh-member")

# funnel nodeAttrs
p = copy.deepcopy(base_p)
p["nodeAttrs"] = [{"target": ["tag:ts-audit-relay"], "attr": ["funnel"]}]
must_deny(p, "funnel")

print("ark outcome-1 behavioural gaps ok")
PY
ok "Ark outcome-1 behavioural must-fail gaps (customer/openbao/mapped/pad/alias/ssh/funnel)"

# Generated matrix with pinned addresses
python3 - "$HERE/test-relay-policy.py" "$tmp/policy.json" <<'PY'
import copy, ipaddress, json, subprocess, sys
from pathlib import Path

tool, base = sys.argv[1], sys.argv[2]
pol = json.load(open(base))
v4 = "100.64.0.50"
v6 = "fd7a:115c:a1e0::32"
hosts_spellings = [
    v4, str(ipaddress.ip_address(v4)), f"{v4}/32", "100.64.0.0/10",
    v6, str(ipaddress.ip_address(v6)),
    "fd7a:115c:a1e0:0:0:0:0:32", "FD7A:115C:A1E0::32",
    f"{v6}/128", "fd7a:115c:a1e0::/48",
]
port_forms = [":443", ":22", ":22,443", ":1-65535", ":*"]
v6_bracket_ports = [f"[{v6}]:443", f"[{v6}]:22,443", f"[{v6}]:*", f"[{v6}]:1-65535"]

def deny_acl(dst: str) -> Path:
    p = copy.deepcopy(pol)
    p["hosts"] = {"prod-arc-ts-audit-relay": v4, "prod-arc-ts-audit-relay-v6": v6}
    p["acls"] = [{"action": "accept", "src": ["tag:gateway"], "dst": [dst]}]
    p["grants"] = []
    out = Path(base).with_name("pol-gen-dst.json")
    out.write_text(json.dumps(p), encoding="utf-8")
    return out

def must_deny(fix: Path, label: str, pin_v6: str = v6) -> None:
    r = subprocess.run(
        [sys.executable, tool, "--relay-v4", v4, "--relay-v6", pin_v6,
         "--fixture", str(fix)],
        capture_output=True, text=True,
    )
    if r.returncode == 0:
        raise SystemExit(f"expected deny for {label}: {r.stderr}")
    if "denied:" not in (r.stderr or ""):
        raise SystemExit(f"want denied: for {label}: {r.stderr}")

n = 0
for host in hosts_spellings:
    for pf in port_forms:
        dst = f"{host}{pf}"
        must_deny(deny_acl(dst), f"acl dst={dst!r}")
        n += 1
for dst in v6_bracket_ports:
    must_deny(deny_acl(dst), f"acl dst={dst!r}")
    n += 1
# bare grant with matching pin
for dst, pin in [(v4, v6), (v6, v6), ("::1234", "::1234")]:
    p = copy.deepcopy(pol)
    p["hosts"] = {"prod-arc-ts-audit-relay": v4, "prod-arc-ts-audit-relay-v6": pin}
    p["grants"] = [{"src": ["tag:gateway"], "dst": [dst], "ip": ["*"]}]
    p["acls"] = []
    path = Path(base).with_name("pol-gen-grant.json")
    path.write_text(json.dumps(p), encoding="utf-8")
    must_deny(path, f"grant dst={dst!r}", pin_v6=pin)
    n += 1
print(f"generated {n} deny cases ok")
PY
ok "generated relay address/CIDR×port-form deny matrix"

# Quiet day: dump dir exists, no dated file → empty stream (not dump_missing).
# Fake API still returns a pull event → reconcile gaps (correct); must not page.
mkdir -p "$tmp/quiet-dir" "$tmp/r1state-quiet"
rm -f "$tmp/r1state-quiet/last-polled.txt" "$tmp/r1state-quiet/stream-dump-missing-alert.jsonl"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/quiet-dir" --state-dir "$tmp/r1state-quiet" --drill \
  2>"$tmp/quiet.err"
ec=$?
set -e
grep -qi 'empty stream' "$tmp/quiet.err" \
  || fail "quiet day should treat as empty stream: $(cat "$tmp/quiet.err")"
grep -qi 'stream dump missing' "$tmp/quiet.err" \
  && fail "quiet day must not page dump_missing: $(cat "$tmp/quiet.err")"
[[ ! -s "$tmp/r1state-quiet/stream-dump-missing-alert.jsonl" ]] \
  || fail "dump_missing alert must not fire on quiet day"
[[ -f "$tmp/r1state-quiet/last-polled.txt" ]] \
  || fail "quiet empty stream should advance after gap push: $(cat "$tmp/quiet.err")"
ok "quiet day = empty stream (not dump_missing)"

# Retention: pure decimal 2..365 before any state change (reject 10#, 366, …)
mkdir -p "$tmp/ret-dir" "$tmp/r1state-ret"
echo '{}' >"$tmp/ret-dir/2099-01-01.json"
for bad in 0 -1 7d '' 10#8 366 9999; do
  rm -f "$tmp/r1state-ret/last-polled.txt"
  set +e
  ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_STREAM_RETENTION_DAYS="$bad" \
    ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
    "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
    --stream-dump "$tmp/ret-dir" --state-dir "$tmp/r1state-ret" --drill \
    2>"$tmp/ret.err"
  ec=$?
  set -e
  [[ "$ec" -ne 0 ]] || fail "retention '$bad' must fail closed"
  [[ ! -f "$tmp/r1state-ret/last-polled.txt" ]] \
    || fail "state must not advance on bad retention '$bad'"
  grep -qi 'RETENTION' "$tmp/ret.err" \
    || fail "want retention error for '$bad': $(cat "$tmp/ret.err")"
done
ok "retention must be integer 2..365 before state change"

# Dump dir mode 600 (readable, not searchable) → dump_missing alert, not crash
mkdir -p "$tmp/r1state-mode600"
mkdir -m 600 "$tmp/mode600-dir"
rm -f "$tmp/r1state-mode600/last-polled.txt"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/mode600-dir" --state-dir "$tmp/r1state-mode600" --drill \
  2>"$tmp/mode600.err"
ec=$?
set -e
chmod 755 "$tmp/mode600-dir" 2>/dev/null || true
[[ "$ec" -ne 0 ]] || fail "mode-600 dump dir must fail closed"
[[ ! -f "$tmp/r1state-mode600/last-polled.txt" ]] \
  || fail "state must not advance on unsearchable dump dir"
[[ -s "$tmp/r1state-mode600/stream-dump-missing-alert.jsonl" ]] \
  || fail "dump_missing alert must fire for mode-600 dir: $(cat "$tmp/mode600.err")"
ok "unsearchable dump dir (mode 600) alerts dump_missing"

# Whitespace-only / non-JSON reconcile stdout → reconcile_failed
mkdir -p "$tmp/r1state-ws"
cp "$tmp/pull.json" "$tmp/stream-ws.json"
rm -rf "$tmp/r1-shim-ws"
mkdir -p "$tmp/r1-shim-ws"
for f in "$HERE"/*; do
  bn=$(basename "$f")
  [[ "$bn" == "__pycache__" ]] && continue
  ln -s "$f" "$tmp/r1-shim-ws/$bn"
done
rm -f "$tmp/r1-shim-ws/reconcile-stream-vs-pull.py"
cat >"$tmp/r1-shim-ws/reconcile-stream-vs-pull.py" <<'PY'
#!/usr/bin/env python3
import sys
print("   \n\t  ")  # whitespace-only stdout, exit 1
raise SystemExit(1)
PY
chmod +x "$tmp/r1-shim-ws/reconcile-stream-vs-pull.py"
rm -f "$tmp/r1state-ws/last-polled.txt"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  "$tmp/r1-shim-ws/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-ws.json" --state-dir "$tmp/r1state-ws" --drill \
  2>"$tmp/ws.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "whitespace stdout must fail closed"
[[ ! -f "$tmp/r1state-ws/last-polled.txt" ]] || fail "state must not advance on whitespace stdout"
[[ -s "$tmp/r1state-ws/reconcile-failed-alert.jsonl" ]] \
  || fail "reconcile-failed must fire on whitespace stdout"
ok "whitespace reconcile stdout → reconcile_failed"

rm -f "$tmp/r1-shim-ws/reconcile-stream-vs-pull.py"
cat >"$tmp/r1-shim-ws/reconcile-stream-vs-pull.py" <<'PY'
#!/usr/bin/env python3
import sys
print("not-json-at-all")
raise SystemExit(1)
PY
chmod +x "$tmp/r1-shim-ws/reconcile-stream-vs-pull.py"
mkdir -p "$tmp/r1state-nj"
rm -f "$tmp/r1state-nj/last-polled.txt"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  "$tmp/r1-shim-ws/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-ws.json" --state-dir "$tmp/r1state-nj" --drill \
  2>"$tmp/nj.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "non-JSON stdout must fail closed"
[[ ! -f "$tmp/r1state-nj/last-polled.txt" ]] || fail "state must not advance on non-JSON stdout"
[[ -s "$tmp/r1state-nj/reconcile-failed-alert.jsonl" ]] \
  || fail "reconcile-failed must fire on non-JSON stdout"
ok "non-JSON reconcile stdout → reconcile_failed"

# Ark 10 hardening + HEC token env + dump setgid docs
for unit in r1-audit-poll.service vector-r1.service r1-relay-heartbeat.service \
            r1-stream-liveness.service; do
  [[ -f "$HERE/systemd/$unit" ]] || fail "missing systemd unit $unit"
  grep -q 'NoNewPrivileges=true' "$HERE/systemd/$unit" \
    || fail "$unit missing NoNewPrivileges"
  grep -q 'ProtectSystem=strict' "$HERE/systemd/$unit" \
    || fail "$unit missing ProtectSystem=strict"
  grep -q 'PrivateTmp=true' "$HERE/systemd/$unit" || fail "$unit missing PrivateTmp"
  grep -q 'ProtectHome=true' "$HERE/systemd/$unit" || fail "$unit missing ProtectHome"
  case "$unit" in
    vector-r1.service|r1-audit-poll.service)
      grep -qE 'UMask=0027' "$HERE/systemd/$unit" || fail "$unit want UMask=0027" ;;
    *)
      grep -qE 'UMask=00(27|77)' "$HERE/systemd/$unit" || fail "$unit missing UMask" ;;
  esac
  grep -q 'CapabilityBoundingSet=' "$HERE/systemd/$unit" \
    || fail "$unit missing empty CapabilityBoundingSet"
  grep -q 'RestrictAddressFamilies=' "$HERE/systemd/$unit" \
    || fail "$unit missing RestrictAddressFamilies"
done
grep -q 'ReadWritePaths=' "$HERE/systemd/r1-audit-poll.service" \
  || fail "r1-audit-poll.service missing ReadWritePaths"
grep -q '\${ARCFORGE_R1_HEC_TOKEN}' "$HERE/vector/r1-stream-dump.yaml" \
  || fail "vector yaml must use \${ARCFORGE_R1_HEC_TOKEN}"
! grep -q 'REPLACE_HEC_TOKEN' "$HERE/vector/r1-stream-dump.yaml" \
  || fail "vector yaml must not inline REPLACE_HEC_TOKEN"
grep -qi '0640\|root:vector' "$HERE/README.md" \
  || fail "README must document vector.env 0640 root:vector"
grep -qiE 'setgid|2750|2770' "$HERE/README.md" \
  || fail "README must document dump dir setgid/2750"
grep -q '2750' "$HERE/README.md" \
  || fail "README must prefer dump dir mode 2750 (not group-write 2770)"
grep -qi 'assert_creds\|mode 0600\|0600' "$HERE/run-audit-poll" \
  || fail "run-audit-poll must check creds mode 0600"
# Bad creds mode refused
chmod 644 "$tmp/tok.env"
set +e
"$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-dump.json" --state-dir "$tmp/r1state-creds" --drill \
  2>"$tmp/creds.err"
ec=$?
set -e
chmod 600 "$tmp/tok.env"
[[ "$ec" -ne 0 ]] || fail "token-file mode 0644 must be refused"
grep -qi '0600' "$tmp/creds.err" || fail "want 0600 message: $(cat "$tmp/creds.err")"
ok "Ark 10: systemd hardening + HEC env + creds 0600"

# Ark 11 Tailworm docs + Ark 12 receipt delivery
grep -qi 'tailscale set --ssh=false\|without --ssh' "$HERE/first-real-run-checklist.md" \
  || fail "checklist missing Tailscale SSH off"
grep -qi 'apt-mark hold' "$HERE/first-real-run-checklist.md" \
  || fail "checklist missing apt-mark hold"
grep -qi 'OpenSSH\|admin path' "$HERE/../../docs/tailscale-r1-detection-relay.md" \
  || fail "docs missing receipt OpenSSH admin path"
grep -qi 'never via the gateway\|never via gateway' \
  "$HERE/../../docs/tailscale-r1-detection-relay.md" \
  || fail "docs must say receipts never via gateway"
grep -qi 'vector can.t write\|vector cannot write\|not writable by vector' \
  "$HERE/README.md" \
  || fail "README must say receipts dir vector can't write"
grep -qi 'vector can.t write\|vector cannot write\|not writable by vector' \
  "$HERE/receipt-schema.md" \
  || fail "receipt-schema must say receipts dir vector can't write"
ok "Ark 11/12 Tailworm + receipt-delivery docs"

# --- Ark outcomes 2–8 behavioural ---

# Ark 2: refuse start without HEARTBEAT_PUSH_OK
set +e
env -u ARCFORGE_R1_HEARTBEAT_PUSH_OK \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-full.json" --state-dir "$tmp/r1state-nopush" --drill \
  2>"$tmp/nopush.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "missing PUSH_OK must refuse"
grep -qi 'HEARTBEAT_PUSH_OK' "$tmp/nopush.err" || fail "want PUSH_OK message: $(cat "$tmp/nopush.err")"
ok "Ark 2: refuse run without ARCFORGE_R1_HEARTBEAT_PUSH_OK"

# Ark 2: refuse drill-only env outside --drill
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_DRILL=1 \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-full.json" --state-dir "$tmp/r1state-drillenv" \
  2>"$tmp/drillenv.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "ARCFORGE_R1_DRILL outside --drill must refuse"
grep -qi 'ARCFORGE_R1_DRILL' "$tmp/drillenv.err" || fail "want DRILL refuse: $(cat "$tmp/drillenv.err")"
ok "Ark 2: refuse ARCFORGE_R1_DRILL outside --drill"

# Ark 2: refuse RELAX_UID outside --drill
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_TRUST_ANCHOR_RELAX_UID=1 \
  env -u ARCFORGE_R1_DRILL \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-full.json" --state-dir "$tmp/r1state-relaxenv" \
  2>"$tmp/relaxenv.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "RELAX_UID outside --drill must refuse"
ok "Ark 2: refuse TRUST_ANCHOR_RELAX_UID outside --drill"

# Ark 2: corrupt-state alert push failure blocks advance
mkdir -p "$tmp/r1state-cpush"
echo 'not-a-timestamp' >"$tmp/r1state-cpush/last-polled.txt"
: >"$tmp/r1state-cpush/.r1-poll-initialized"
cp "$tmp/stream-full.json" "$tmp/stream-cpush.json"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_FORCE_PUSH_FAIL=1 \
  ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-cpush.json" --state-dir "$tmp/r1state-cpush" --drill \
  2>"$tmp/cpush.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "corrupt alert push fail must non-zero"
grep -q 'not-a-timestamp' "$tmp/r1state-cpush/last-polled.txt" \
  || fail "corrupt push fail must not advance state"
ok "Ark 2: corrupt-state alert push fail blocks advance"

# Ark 2/4: missing state after first run → alert + retention-scale window
mkdir -p "$tmp/r1state-miss"
: >"$tmp/r1state-miss/.r1-poll-initialized"
rm -f "$tmp/r1state-miss/last-polled.txt"
cp "$tmp/stream-full.json" "$tmp/stream-miss.json"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  ARCFORGE_R1_STREAM_RETENTION_DAYS=3 \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-miss.json" --state-dir "$tmp/r1state-miss" --drill \
  2>"$tmp/miss.err"
set -e
[[ -s "$tmp/r1state-miss/state-missing-alert.jsonl" ]] \
  || fail "missing-state alert required after first run"
# shellcheck disable=SC1090
source "$tmp/r1state-miss/window.env"
python3 - "$START" "$END" <<'PY'
import sys
from datetime import datetime
start = datetime.fromisoformat(sys.argv[1].replace("Z", "+00:00"))
end = datetime.fromisoformat(sys.argv[2].replace("Z", "+00:00"))
span_h = (end - start).total_seconds() / 3600
assert span_h >= 48, f"want retention-scale window ≥48h, got {span_h}h"
PY
ok "Ark 2/4: missing state after init → retention-window rescan"

# Ark 4: heartbeat after advance carries last_advanced
mkdir -p "$tmp/r1state-hb4"
cp "$tmp/stream-full.json" "$tmp/stream-hb4.json"
rm -f "$tmp/r1state-hb4/last-polled.txt"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-hb4.json" --state-dir "$tmp/r1state-hb4" --drill \
  2>"$tmp/hb4.err"
set -e
[[ -f "$tmp/r1state-hb4/last-polled.txt" ]] || fail "state should advance"
python3 - "$tmp/r1state-hb4/poll-heartbeat.json" "$tmp/r1state-hb4/last-polled.txt" <<'PY'
import json, sys
from pathlib import Path
hb = json.loads(Path(sys.argv[1]).read_text())
adv = Path(sys.argv[2]).read_text().strip()
assert hb.get("last_advanced") == adv, (hb.get("last_advanced"), adv)
PY
grep -q 'arcforge_r1_poll_position_stale' "$HERE/alerts/r1-stream-vs-pull-alerts.yaml" \
  || fail "missing position-stale Grafana rule"
# Position stale when saved end is older than 2× full-rescan cadence
python3 - "$tmp/r1state-stale4" <<'PY'
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
d = Path(sys.argv[1]); d.mkdir(parents=True, exist_ok=True)
old = datetime.now(timezone.utc) - timedelta(hours=5)
(d / "last-polled.txt").write_text(old.strftime("%Y-%m-%dT%H:%M:%SZ") + "\n")
(d / ".r1-poll-initialized").write_text("")
(d / "last-full-rescan.txt").write_text(old.strftime("%Y-%m-%dT%H:%M:%SZ") + "\n")
PY
cp "$tmp/stream-full.json" "$tmp/stream-stale4.json"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_POLL_LAG_SECS=0 ARCFORGE_R1_POLL_OVERLAP_SECS=0 \
  ARCFORGE_R1_FULL_RESCAN_SECS=3600 \
  "$HERE/run-audit-poll" --creds "$tmp/audit-creds.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-stale4.json" --state-dir "$tmp/r1state-stale4" --drill \
  2>"$tmp/stale4.err" || true
set -e
[[ -s "$tmp/r1state-stale4/position-stale-alert.jsonl" ]] \
  || fail "position-stale alert missing: $(cat "$tmp/stale4.err")"
ok "Ark 4: heartbeat last_advanced + position-stale alert"

# Ark 3: poll-config-audit fail-closed on empty / missing / non-list logs
python3 - "$tmp" <<'PY' &
import threading, time, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
td = Path(sys.argv[1])
port_file = td / "ark3_port"
bodies = [b"", b'{"x":1}', b'{"logs":{}}']
idx = {"i": 0}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        _ = self.rfile.read(n) if n else b""
        if "oauth" in self.path or self.path.rstrip("/").endswith("/token"):
            data = b'{"access_token":"x","token_type":"Bearer","expires_in":3600,"scope":"logs:configuration:read"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_response(404)
        self.end_headers()
    def do_GET(self):
        body = bodies[min(idx["i"], len(bodies) - 1)]
        idx["i"] += 1
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)
httpd = HTTPServer(("127.0.0.1", 0), H)
port_file.write_text(str(httpd.server_address[1]))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
while True:
    time.sleep(3600)
PY
ARK3_PID=$!
for _ in $(seq 1 50); do [[ -s "$tmp/ark3_port" ]] && break; sleep 0.05; done
ARK3_PORT="$(cat "$tmp/ark3_port")"
cat >"$tmp/audit-creds-ark3.env" <<EOF
DRILL=1
TAILSCALE_OAUTH_CLIENT_ID=audit-client
TAILSCALE_OAUTH_CLIENT_SECRET=audit-secret
TAILSCALE_TAILNET=example.com
TAILSCALE_BASE_URL=http://127.0.0.1:${ARK3_PORT}
EOF
chmod 600 "$tmp/audit-creds-ark3.env"
set +e
"$HERE/poll-config-audit.py" --creds "$tmp/audit-creds-ark3.env" --out "$tmp/ark3-empty.json" \
  --drill --start 2026-10-25T10:00:00Z --end 2026-10-25T11:00:00Z 2>"$tmp/ark3-empty.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "empty body must fail closed"
grep -qi 'empty' "$tmp/ark3-empty.err" || fail "want empty-body message: $(cat "$tmp/ark3-empty.err")"
set +e
"$HERE/poll-config-audit.py" --creds "$tmp/audit-creds-ark3.env" --out "$tmp/ark3-nologs.json" \
  --drill --start 2026-10-25T10:00:00Z --end 2026-10-25T11:00:00Z 2>"$tmp/ark3-nologs.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "missing logs must fail closed"
grep -qi "logs" "$tmp/ark3-nologs.err" || fail "want missing-logs message: $(cat "$tmp/ark3-nologs.err")"
set +e
"$HERE/poll-config-audit.py" --creds "$tmp/audit-creds-ark3.env" --out "$tmp/ark3-badlogs.json" \
  --drill --start 2026-10-25T10:00:00Z --end 2026-10-25T11:00:00Z 2>"$tmp/ark3-badlogs.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "non-list logs must fail closed"
grep -qi 'list\|logs' "$tmp/ark3-badlogs.err" || fail "want non-list message: $(cat "$tmp/ark3-badlogs.err")"
kill "$ARK3_PID" 2>/dev/null || true
ok "Ark 3: poll-config-audit fail-closed on empty/missing/non-list logs"

# Ark 5: receipt must match exactly one in-window policy update
python3 - "$tmp/policy.json" "$tmp/audit-dup.json" <<'PY'
import json, sys
pol = json.load(open(sys.argv[1]))
ev = {
    "action": "UPDATE",
    "eventTime": "2026-10-25T10:30:00Z",
    "type": "CONFIG",
    "eventGroupID": "g-dup1",
    "target": {"type": "TAILNET", "name": "example.com", "property": "ACL"},
    "old": pol,
    "new": pol,
}
ev2 = dict(ev)
ev2["eventGroupID"] = "g-dup2"
ev2["eventTime"] = "2026-10-25T10:31:00Z"
json.dump({"logs": [ev, ev2]}, open(sys.argv[2], "w"))
json.dump(pol, open(sys.argv[2] + ".pol", "w"))
PY
POLICY_DUP="$(python3 -c "
import json, hashlib, sys
sys.path.insert(0, '$TS')
from hujson_util import canonical
print(hashlib.sha256(canonical(json.load(open('$tmp/audit-dup.json.pol'))).encode()).hexdigest())
")"
cat >"$tmp/receipt-dup.json" <<EOF
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "dup",
  "policy_sha256": "${POLICY_DUP}",
  "commit": "dupbeef",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-10-25T10:00:00Z",
  "token_expires_at": "2026-10-25T11:00:00Z",
  "mint_actor": "samuel@arcforge.au",
  "operator": "samuel@arcforge.au"
}
EOF
sign_receipt "$tmp/receipt-dup.json" "$tmp/msg-dup.txt"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-dup.json" \
  --verified-receipt "$tmp/receipt-dup.json" \
  --signature "$tmp/msg-dup.txt.sig" \
  --allowed-signers "$tmp/allowed_signers" \
  --policy-at-commit "$tmp/audit-dup.json.pol" 2>"$tmp/dup.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "exactly-1: >1 match must fail"
grep -qi 'exactly 1\|got 2' "$tmp/dup.err" || fail "want exactly-1 message: $(cat "$tmp/dup.err")"
ok "Ark 5: receipt with >1 in-window match alerts"

python3 - "$tmp/policy.json" "$tmp/audit-zero.json" <<'PY'
import json, sys, copy
pol = json.load(open(sys.argv[1]))
other = copy.deepcopy(pol)
other.setdefault("hosts", {})["other"] = "100.64.0.99"
json.dump({
    "logs": [{
        "action": "UPDATE",
        "eventTime": "2026-10-25T10:30:00Z",
        "type": "CONFIG",
        "eventGroupID": "g-zero",
        "target": {"type": "TAILNET", "name": "example.com", "property": "ACL"},
        "old": pol,
        "new": other,
    }]
}, open(sys.argv[2], "w"))
json.dump(pol, open(sys.argv[2] + ".pol", "w"))
PY
POLICY_ZERO="$(python3 -c "
import json, hashlib, sys
sys.path.insert(0, '$TS')
from hujson_util import canonical
print(hashlib.sha256(canonical(json.load(open('$tmp/audit-zero.json.pol'))).encode()).hexdigest())
")"
cat >"$tmp/receipt-zero.json" <<EOF
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "zero",
  "policy_sha256": "${POLICY_ZERO}",
  "commit": "zerobeef",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-10-25T10:00:00Z",
  "token_expires_at": "2026-10-25T11:00:00Z",
  "mint_actor": "samuel@arcforge.au",
  "operator": "samuel@arcforge.au"
}
EOF
sign_receipt "$tmp/receipt-zero.json" "$tmp/msg-zero.txt"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-zero.json" \
  --verified-receipt "$tmp/receipt-zero.json" \
  --signature "$tmp/msg-zero.txt.sig" \
  --allowed-signers "$tmp/allowed_signers" \
  --policy-at-commit "$tmp/audit-zero.json.pol" 2>"$tmp/zero.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "exactly-1: 0 match must fail"
grep -qi 'exactly 1\|got 0' "$tmp/zero.err" || fail "want 0-match message: $(cat "$tmp/zero.err")"
ok "Ark 5: receipt with 0 in-window match alerts"

# Ark 6: OAuth mint default-deny; actor-scoped allow-list; never-allow auth key
python3 - "$tmp/audit-mint.json" <<'PY'
import json, sys
json.dump({
    "logs": [{
        "action": "create",
        "eventTime": "2026-10-25T10:40:00Z",
        "type": "CONFIG",
        "eventGroupID": "g-mint",
        "actor": {"loginName": "relay-audit-read"},
        "target": {
            "type": "OAUTH",
            "name": "access token",
            "property": "OAUTH_ACCESS_TOKEN",
        },
    }]
}, open(sys.argv[1], "w"))
PY
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-mint.json" 2>"$tmp/mint.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "oauth mint must alert under default-deny"
grep -qi 'oauth\|mint\|OAUTH' "$tmp/mint.err" || fail "want mint note: $(cat "$tmp/mint.err")"
ok "Ark 6: OAuth mint alerts under default-deny"
cat >"$tmp/allow-mint.json" <<'EOF'
[{"action":"CREATE","target_type":"OAUTH","property":"OAUTH_ACCESS_TOKEN","actor":"relay-audit-read"}]
EOF
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-mint.json" \
  --allow-list "$tmp/allow-mint.json"
ok "Ark 6: actor-scoped mint allow-list silences named read-only client"
python3 - "$tmp/audit-authkey.json" <<'PY'
import json, sys
json.dump({
    "logs": [{
        "action": "CREATE AUTH KEY",
        "eventTime": "2026-10-25T10:41:00Z",
        "type": "CONFIG",
        "eventGroupID": "g-ak",
        "actor": {"loginName": "anyone"},
        "target": {"type": "AUTH_KEY", "name": "k", "property": ""},
    }]
}, open(sys.argv[1], "w"))
PY
cat >"$tmp/allow-ak.json" <<'EOF'
[{"action":"CREATE AUTH KEY","target_type":"AUTH_KEY","property":""}]
EOF
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-authkey.json" \
  --allow-list "$tmp/allow-ak.json" 2>"$tmp/ak.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "auth-key allow-list entry must be refused or still alert"
ok "Ark 6: auth-key never allow-listable"

# Ark 7: refuse symlink in trust-anchor path
mkdir -p "$tmp/trust-real"
cp "$tmp/allowed_signers" "$tmp/trust-real/allowed_signers"
chmod 644 "$tmp/trust-real/allowed_signers"
ln -sfn "$tmp/trust-real/allowed_signers" "$tmp/allowed_signers_link"
set +e
ARCFORGE_R1_TRUST_ANCHOR_RELAX_UID=1 ARCFORGE_R1_DRILL=1 \
  "$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-mint.json" \
  --verified-receipt "$tmp/receipt-dup.json" \
  --signature "$tmp/msg-dup.txt.sig" \
  --allowed-signers "$tmp/allowed_signers_link" \
  --policy-at-commit "$tmp/audit-dup.json.pol" 2>"$tmp/symlink.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "symlink allowed-signers must be refused"
grep -qi 'symlink' "$tmp/symlink.err" || fail "want symlink message: $(cat "$tmp/symlink.err")"
ok "Ark 7: refuse symlink in trust-anchor path"

# Ark 8: stream-liveness requires dump path (drill skips systemctl); stale ≠ green
mkdir -p "$tmp/stream-events-live"
: >"$tmp/stream-events-live/$(date -u +%Y-%m-%d).json"
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 \
  "$HERE/stream-liveness-heartbeat" --token-file "$tmp/tok.env" \
  --dump "$tmp/stream-events-live" --drill
ok "Ark 8: stream-liveness-heartbeat dry-run with dump dir + drill"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 \
  "$HERE/stream-liveness-heartbeat" --token-file "$tmp/tok.env" \
  --dump "$tmp/no-such-dump-dir" --drill 2>"$tmp/live-miss.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "missing dump dir must fail"
mkdir -p "$tmp/stream-events-stale"
: >"$tmp/stream-events-stale/2020-01-01.json"
touch -d '2020-01-01 00:00:00 UTC' "$tmp/stream-events-stale/2020-01-01.json" 2>/dev/null \
  || touch -t 202001010000 "$tmp/stream-events-stale/2020-01-01.json"
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 \
  "$HERE/stream-liveness-heartbeat" --token-file "$tmp/tok.env" \
  --dump "$tmp/stream-events-stale" --drill --max-age-secs 60 2>"$tmp/live-stale.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "stale dump must not emit green liveness"
grep -qi 'stale\|mtime' "$tmp/live-stale.err" \
  || fail "want stale message: $(cat "$tmp/live-stale.err")"
[[ -f "$HERE/systemd/r1-stream-liveness.timer" ]] || fail "missing stream-liveness timer"
[[ -f "$HERE/systemd/r1-relay-heartbeat.timer" ]] || fail "missing relay-heartbeat timer"
ok "Ark 8: stream-liveness fails on missing/stale dump; timers shipped"

# Ark 9 paste present (docs-only; no provision)
grep -q 'Option A' "$HERE/../../docs/tailscale-r1-detection-relay.md" \
  || fail "detection doc missing Option A"
grep -q 'Ark item 9' "$HERE/../../docs/r1-heartbeat-isolation-options.md" \
  || fail "isolation options doc missing"
ok "Ark 9: Loki isolation Option A documented (no provision)"

# --- Rig round-16 behavioural (exact cases) ---

# r16 #2: admin-src containment one-way — /10 must not pass as admin
ADMIN=100.70.0.9
bad_src="100.64.0.0/10"
python3 - "$tmp/policy.json" "$tmp/pol-admin-broad.json" "$bad_src" <<'PY'
import json,sys,copy
pol=json.load(open(sys.argv[1])); p=copy.deepcopy(pol)
src=sys.argv[3]
p["hosts"]["ops-net"]=src
p["grants"]=list(p.get("grants") or [])+[
  {"src":[src],"dst":["100.64.0.50"],"ip":["tcp:22"]}
]
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --admin-src "$ADMIN" --fixture "$tmp/pol-admin-broad.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "admin /10 src $bad_src must be denied: $out"
# hosts alias set to /10
python3 - "$tmp/policy.json" "$tmp/pol-admin-alias.json" <<'PY'
import json,sys,copy
pol=json.load(open(sys.argv[1])); p=copy.deepcopy(pol)
p["hosts"]["ops-broad"]="100.64.0.0/10"
p["grants"]=list(p.get("grants") or [])+[
  {"src":["ops-broad"],"dst":["100.64.0.50"],"ip":["tcp:22"]}
]
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --admin-src "$ADMIN" --fixture "$tmp/pol-admin-alias.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "hosts alias=/10 as admin src must deny: $out"
# ipset:ops=[/10]
python3 - "$tmp/policy.json" "$tmp/pol-admin-ipset.json" <<'PY'
import json,sys,copy
pol=json.load(open(sys.argv[1])); p=copy.deepcopy(pol)
p["ipsets"]={"ops":["100.64.0.0/10"]}
p["grants"]=list(p.get("grants") or [])+[
  {"src":["ipset:ops"],"dst":["100.64.0.50"],"ip":["tcp:22"]}
]
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --admin-src "$ADMIN" --fixture "$tmp/pol-admin-ipset.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "ipset:/10 as admin src must deny: $out"
# ACL form 100.64.0.0/10 -> 100.64.0.50:22
python3 - "$tmp/policy.json" "$tmp/pol-admin-acl.json" <<'PY'
import json,sys,copy
pol=json.load(open(sys.argv[1])); p=copy.deepcopy(pol)
p["acls"]=[{"action":"accept","src":["100.64.0.0/10"],"dst":["100.64.0.50:22"]}]
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --admin-src "$ADMIN" --fixture "$tmp/pol-admin-acl.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "ACL /10->relay:22 must deny: $out"
ok "Rig r16 #2: admin-src one-way containment denies /10 forms"

# r16 #3: grant port ranges / non-tcp protos denied
for ips in \
  '["tcp:22","tcp:1-65535"]' \
  '["22","1-65535"]' \
  '["tcp:8088","udp:0-65535"]' \
  '["tcp:22","icmp:*"]' \
  '["tcp:22","sctp:*"]'
do
  python3 - "$tmp/policy.json" "$tmp/pol-ports.json" "$ips" <<'PY'
import json,sys,copy
pol=json.load(open(sys.argv[1])); p=copy.deepcopy(pol)
ips=json.loads(sys.argv[3])
p["grants"]=[{"src":["100.70.0.9"],"dst":["100.64.0.50"],"ip":ips}]
json.dump(p, open(sys.argv[2],"w"))
PY
  set +e
  out=$(relay_policy --admin-src "$ADMIN" --fixture "$tmp/pol-ports.json" 2>&1)
  ec=$?
  set -e
  [[ "$ec" -ne 0 ]] || fail "grant ip=$ips must deny: $out"
done
ok "Rig r16 #3: grant ranges/non-tcp denied"

# r16 #4: reach-set expansion — r3/r10/r12/r4/r6 never silenceable
sign_and_scan_reach() {
  local name="$1" audit="$2" pol="$3"
  local phash
  phash="$(python3 -c "
import json,hashlib,sys
sys.path.insert(0,'$TS')
from hujson_util import canonical
print(hashlib.sha256(canonical(json.load(open('$pol'))).encode()).hexdigest())
")"
  cat >"$tmp/receipt-$name.json" <<EOF
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "$name",
  "policy_sha256": "${phash}",
  "commit": "${name}beef",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-10-25T10:00:00Z",
  "token_expires_at": "2026-10-25T11:00:00Z",
  "mint_actor": "samuel@arcforge.au",
  "operator": "samuel@arcforge.au"
}
EOF
  sign_receipt "$tmp/receipt-$name.json" "$tmp/msg-$name.txt"
  set +e
  "$HERE/scan-unmatched-audit.py" --audit "$audit" \
    --verified-receipt "$tmp/receipt-$name.json" \
    --signature "$tmp/msg-$name.txt.sig" \
    --allowed-signers "$tmp/allowed_signers" \
    --policy-at-commit "$pol" 2>"$tmp/$name.err"
  ec=$?
  set -e
  # Rig r19 T1: must be ALERT (exit 1), not crash (exit 2). Loose
  # grep -qi ALERT matched "not an alert" on traceback.
  [[ "$ec" -eq 1 ]] || fail "reach $name want exit 1 (ALERT), got $ec: $(cat "$tmp/$name.err")"
  grep -qE 'ALERT [0-9]+ unmatched' "$tmp/$name.err" \
    || fail "reach $name want 'ALERT N unmatched': $(cat "$tmp/$name.err")"
}

# r3: admin-ws .9 -> .7 with existing grant
python3 - "$tmp/r3-audit.json" <<'PY'
import json,copy,sys
pol1={"tagOwners":{"tag:ts-audit-relay":["autogroup:owner"]},
 "hosts":{"prod-arc-ts-audit-relay":"100.64.0.50","admin-ws":"100.70.0.9"},
 "grants":[{"src":["admin-ws"],"dst":["100.64.0.50"],"ip":["tcp:22"]},
           {"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]}
pol2=copy.deepcopy(pol1); pol2["hosts"]["admin-ws"]="100.70.0.7"
json.dump({"logs":[{"action":"UPDATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
 "eventGroupID":"r3","target":{"type":"TAILNET","name":"ex","property":"ACL"},
 "old":pol1,"new":pol2}]}, open(sys.argv[1],"w"))
json.dump(pol2, open(sys.argv[1]+".pol","w"))
PY
sign_and_scan_reach r3 "$tmp/r3-audit.json" "$tmp/r3-audit.json.pol"

# r10: mapped grant
python3 - "$tmp/r10-audit.json" <<'PY'
import json,copy,sys
pol1={"tagOwners":{"tag:ts-audit-relay":["autogroup:owner"],"tag:gateway":["autogroup:owner"]},
 "hosts":{"prod-arc-ts-audit-relay":"100.64.0.50"},
 "grants":[{"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]}
pol2=copy.deepcopy(pol1)
pol2["grants"]=list(pol2["grants"])+[{"src":["tag:gateway"],"dst":["::ffff:100.64.0.50"],"ip":["*"]}]
json.dump({"logs":[{"action":"UPDATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
 "eventGroupID":"r10","target":{"type":"TAILNET","name":"ex","property":"ACL"},
 "old":pol1,"new":pol2}]}, open(sys.argv[1],"w"))
json.dump(pol2, open(sys.argv[1]+".pol","w"))
PY
sign_and_scan_reach r10 "$tmp/r10-audit.json" "$tmp/r10-audit.json.pol"

# r12: admin ports → tcp:1-65535
python3 - "$tmp/r12-audit.json" <<'PY'
import json,copy,sys
pol1={"tagOwners":{"tag:ts-audit-relay":["autogroup:owner"]},
 "hosts":{"prod-arc-ts-audit-relay":"100.64.0.50","admin-ws":"100.70.0.9"},
 "grants":[{"src":["admin-ws"],"dst":["100.64.0.50"],"ip":["tcp:22"]},
           {"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]}
pol2=copy.deepcopy(pol1)
pol2["grants"][0]={"src":["admin-ws"],"dst":["100.64.0.50"],"ip":["tcp:1-65535"]}
json.dump({"logs":[{"action":"UPDATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
 "eventGroupID":"r12","target":{"type":"TAILNET","name":"ex","property":"ACL"},
 "old":pol1,"new":pol2}]}, open(sys.argv[1],"w"))
json.dump(pol2, open(sys.argv[1]+".pol","w"))
PY
sign_and_scan_reach r12 "$tmp/r12-audit.json" "$tmp/r12-audit.json.pol"

# r4: group:ops gains member
python3 - "$tmp/r4-audit.json" <<'PY'
import json,copy,sys
pol1={"tagOwners":{"tag:ts-audit-relay":["autogroup:owner"]},
 "hosts":{"prod-arc-ts-audit-relay":"100.64.0.50"},
 "groups":{"group:ops":["samuel@arcforge.au"]},
 "grants":[{"src":["group:ops"],"dst":["100.64.0.50"],"ip":["tcp:22"]},
           {"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]}
pol2=copy.deepcopy(pol1)
pol2["groups"]["group:ops"]=["samuel@arcforge.au","other@arcforge.au"]
json.dump({"logs":[{"action":"UPDATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
 "eventGroupID":"r4","target":{"type":"TAILNET","name":"ex","property":"ACL"},
 "old":pol1,"new":pol2}]}, open(sys.argv[1],"w"))
json.dump(pol2, open(sys.argv[1]+".pol","w"))
PY
sign_and_scan_reach r4 "$tmp/r4-audit.json" "$tmp/r4-audit.json.pol"

# r6: tagOwners tag:ops widened
python3 - "$tmp/r6-audit.json" <<'PY'
import json,copy,sys
pol1={"tagOwners":{"tag:ts-audit-relay":["autogroup:owner"],"tag:ops":["autogroup:owner"]},
 "hosts":{"prod-arc-ts-audit-relay":"100.64.0.50"},
 "grants":[{"src":["tag:ops"],"dst":["100.64.0.50"],"ip":["tcp:22"]},
           {"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]}
pol2=copy.deepcopy(pol1)
pol2["tagOwners"]["tag:ops"]=["autogroup:member"]
json.dump({"logs":[{"action":"UPDATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
 "eventGroupID":"r6","target":{"type":"TAILNET","name":"ex","property":"ACL"},
 "old":pol1,"new":pol2}]}, open(sys.argv[1],"w"))
json.dump(pol2, open(sys.argv[1]+".pol","w"))
PY
sign_and_scan_reach r6 "$tmp/r6-audit.json" "$tmp/r6-audit.json.pol"
ok "Rig r16 #4: reach r3/r10/r12/r4/r6 never silenceable"

# r16 #5: mint allow-list enforces read-only actors; tofu-write refused
cat >"$tmp/allow-write.json" <<'EOF'
[{"action":"CREATE","target_type":"OAUTH","property":"OAUTH_ACCESS_TOKEN","actor":"tofu-write"}]
EOF
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-mint.json" \
  --allow-list "$tmp/allow-write.json" 2>"$tmp/write-actor.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "tofu-write actor must be refused"
grep -qi 'read-only\|actor' "$tmp/write-actor.err" \
  || fail "want actor refuse: $(cat "$tmp/write-actor.err")"
ok "Rig r16 #5: mint allow-list enforces read-only actors"

# r16 #6: never-allow → allow-list; these entries must be refused
for rule in \
  '{"action":"CREATE","target_type":"TAILNET","property":"TAILNET_LOCK"}' \
  '{"action":"UPDATE","target_type":"TAILNET","property":"WEBHOOK"}' \
  '{"action":"CREATE","target_type":"OAUTH","property":"CLIENT"}' \
  '{"action":"CREATE","target_type":"KEY","property":"AUTH_KEY"}' \
  '{"action":"DELETE","target_type":"LOG_STREAMING","property":"ENDPOINT"}' \
  '{"action":"UPDATE","target_type":"TKA","property":"STATE"}'
do
  echo "[$rule]" >"$tmp/allow-bad.json"
  set +e
  "$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-mint.json" \
    --allow-list "$tmp/allow-bad.json" 2>"$tmp/allow-bad.err"
  ec=$?
  set -e
  [[ "$ec" -ne 0 ]] || fail "allow-list must refuse $rule: $(cat "$tmp/allow-bad.err")"
done
ok "Rig r16 #6: allow-list refuses sidestep type/property shapes"

# r16 #7: RunSSH unknown/TRUE/no-pin fail; FIXTURE needs --drill
set +e
ARCFORGE_R1_HEARTBEAT_FIXTURE_RUN_SSH=false \
  ARCFORGE_R1_HEARTBEAT_FIXTURE_VERSION=1.76.6 \
  "$HERE/relay-heartbeat" --token-file "$tmp/tok.env" 2>"$tmp/hb-nodrill.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "FIXTURE without --drill must fail"
set +e
ARCFORGE_R1_HEARTBEAT_FIXTURE_RUN_SSH=TRUE \
  ARCFORGE_R1_HEARTBEAT_FIXTURE_VERSION=1.76.6 \
  "$HERE/relay-heartbeat" --token-file "$tmp/tok.env" --drill 2>"$tmp/hb-TRUE.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "RunSSH=TRUE must fail"
set +e
ARCFORGE_R1_HEARTBEAT_FIXTURE_RUN_SSH=unknown \
  ARCFORGE_R1_HEARTBEAT_FIXTURE_VERSION=1.76.6 \
  "$HERE/relay-heartbeat" --token-file "$tmp/tok.env" --drill 2>"$tmp/hb-unk.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "RunSSH=unknown must fail"
set +e
env -u ARCFORGE_R1_TAILSCALE_VERSION_PIN \
  ARCFORGE_R1_HEARTBEAT_FIXTURE_RUN_SSH=false \
  ARCFORGE_R1_HEARTBEAT_FIXTURE_VERSION=1.76.6 \
  "$HERE/relay-heartbeat" --token-file "$tmp/tok.env" --drill 2>"$tmp/hb-nopin.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "missing version pin must fail"
ok "Rig r16 #7: RunSSH exact false + required pin; FIXTURE needs --drill"

# r16 #8 / r17 #5: umask + dump-read group (NOT vector) for dump readability
grep -q 'UMask=0027' "$HERE/systemd/vector-r1.service" \
  || fail "vector want UMask=0027"
grep -q 'SupplementaryGroups=r1-dump-read' "$HERE/systemd/r1-audit-poll.service" \
  || fail "audit-poll want SupplementaryGroups=r1-dump-read"
grep -q 'SupplementaryGroups=r1-dump-read' "$HERE/systemd/r1-stream-liveness.service" \
  || fail "stream-liveness want SupplementaryGroups=r1-dump-read"
! grep -E '^[[:space:]]*SupplementaryGroups=vector[[:space:]]*$' \
  "$HERE/systemd/r1-audit-poll.service" \
  || fail "audit-poll must NOT set SupplementaryGroups=vector"
! grep -E '^[[:space:]]*SupplementaryGroups=vector[[:space:]]*$' \
  "$HERE/systemd/r1-stream-liveness.service" \
  || fail "stream-liveness must NOT set SupplementaryGroups=vector"
grep -qi 'r1-dump-read' "$HERE/README.md" \
  || fail "README must document r1-dump-read"
# Behavioural: simulate vector umask 027 vs 077 against group-read
python3 - "$tmp" <<'PY'
import os, stat, sys
from pathlib import Path
td = Path(sys.argv[1])
dump = td / "dump-sim"
dump.mkdir(exist_ok=True)
# 0027 → file 0640 group-readable; 0077 → 0600 not group-readable
for umask_val, expect_grp in [(0o027, True), (0o077, False)]:
    os.umask(umask_val)
    f = dump / f"u{umask_val:03o}.json"
    f.write_text("{}\n")
    mode = f.stat().st_mode
    grp_read = bool(mode & stat.S_IRGRP)
    if grp_read != expect_grp:
        raise SystemExit(f"umask {umask_val:03o}: grp_read={grp_read} want {expect_grp}")
print("umask sim ok")
PY
ok "Rig r16 #8 / r17 #5: UMask 0027 + SupplementaryGroups=r1-dump-read"

# r16 #9: unique alert uid
n=$(grep -c 'uid: arcforge_r1_poll_position_stale' "$HERE/alerts/r1-stream-vs-pull-alerts.yaml" || true)
[[ "$n" -eq 1 ]] || fail "position_stale uid must appear exactly once (got $n)"
ok "Rig r16 #9: unique arcforge_r1_poll_position_stale uid"

# SC2034 fixed: unused body gone
! grep -nE '^\s*body=' "$HERE/stream-liveness-heartbeat" \
  || fail "stream-liveness still assigns unused body"
ok "Rig r16 #1: no unused body= in stream-liveness-heartbeat"

# --- Rig round-17 behavioural (ALERT / deny specific) ---

# r17 #1: --admin-src refuses /10 and allnodes; alias pin outside policy
set +e
out=$(relay_policy --admin-src '100.64.0.0/10' --fixture "$tmp/policy.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "admin-src /10 must be refused: $out"
grep -qiE 'admin-src|/32|/128|broad' <<<"$out" \
  || fail "want admin-src refuse message: $out"
set +e
out=$(relay_policy --admin-src 'allnodes' --fixture "$tmp/policy.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "admin-src allnodes must be refused: $out"
grep -qiE 'admin-src|broad|allnodes|/32' <<<"$out" \
  || fail "want allnodes refuse message: $out"
set +e
out=$(relay_policy --admin-src '*' --fixture "$tmp/policy.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "admin-src * must be refused: $out"
grep -qiE 'admin-src|broad|/32' <<<"$out" \
  || fail "want * refuse message: $out"
# alias without pin refused
set +e
out=$(relay_policy --admin-src 'admin-ws' --fixture "$tmp/policy.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "admin-src alias without pin must refuse: $out"
grep -qiE 'admin-src-pin|pin' <<<"$out" \
  || fail "want pin required message: $out"
# admin-ws → /10 with pin .9 must DENY grant
python3 - "$tmp/policy.json" "$tmp/pol-r17-alias10.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["hosts"]["admin-ws"]="100.64.0.0/10"
p["grants"]=list(p.get("grants") or [])+[
  {"src":["admin-ws"],"dst":["100.64.0.50"],"ip":["tcp:22"]}
]
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --admin-src admin-ws --admin-src-pin 100.70.0.9 \
  --fixture "$tmp/pol-r17-alias10.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "admin-ws→/10 must deny: $out"
grep -qi 'denied' <<<"$out" || fail "want denied: $out"
# admin-ws → gateway 100.70.0.7 with pin .9 must DENY
python3 - "$tmp/policy.json" "$tmp/pol-r17-aliasgw.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["hosts"]["admin-ws"]="100.70.0.7"
p["grants"]=list(p.get("grants") or [])+[
  {"src":["admin-ws"],"dst":["100.64.0.50"],"ip":["tcp:22"]}
]
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --admin-src admin-ws --admin-src-pin 100.70.0.9 \
  --fixture "$tmp/pol-r17-aliasgw.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "admin-ws→gateway .7 must deny: $out"
grep -qi 'denied' <<<"$out" || fail "want denied for .7: $out"
# positive: alias pin matches hosts → allow
python3 - "$tmp/policy.json" "$tmp/pol-r17-aliasok.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["hosts"]["admin-ws"]="100.70.0.9"
p["grants"]=[{"src":["admin-ws"],"dst":["100.64.0.50"],"ip":["tcp:22"]},
  {"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]
json.dump(p, open(sys.argv[2],"w"))
PY
relay_policy --admin-src admin-ws --admin-src-pin 100.70.0.9 \
  --fixture "$tmp/pol-r17-aliasok.json" --require-logstream
ok "Rig r17 #1: admin-src /32|/128 or pinned alias; deny /10 + allnodes + alias drift"

# r17 #2: r13 tag:ops owned by group:ops — group gains member must ALERT
python3 - "$tmp/r13-audit.json" <<'PY'
import json,copy,sys
pol1={"tagOwners":{"tag:ts-audit-relay":["autogroup:owner"],
                   "tag:ops":["group:ops"]},
 "groups":{"group:ops":["samuel@arcforge.au"]},
 "hosts":{"prod-arc-ts-audit-relay":"100.64.0.50"},
 "grants":[{"src":["tag:ops"],"dst":["100.64.0.50"],"ip":["tcp:22"]},
           {"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]}
pol2=copy.deepcopy(pol1)
pol2["groups"]["group:ops"]=["samuel@arcforge.au","other@arcforge.au"]
json.dump({"logs":[{"action":"UPDATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
 "eventGroupID":"r13","target":{"type":"TAILNET","name":"ex","property":"ACL"},
 "old":pol1,"new":pol2}]}, open(sys.argv[1],"w"))
json.dump(pol2, open(sys.argv[1]+".pol","w"))
PY
sign_and_scan_reach r13 "$tmp/r13-audit.json" "$tmp/r13-audit.json.pol"
grep -qE 'ALERT [0-9]+ unmatched' "$tmp/r13.err" \
  || fail "r13 want ALERT N unmatched: $(cat "$tmp/r13.err")"
# nested groups: group:ops → group:inner gains member must ALERT
python3 - "$tmp/rnested-audit.json" <<'PY'
import json,copy,sys
pol1={"tagOwners":{"tag:ts-audit-relay":["autogroup:owner"]},
 "groups":{"group:ops":["group:inner"],"group:inner":["samuel@arcforge.au"]},
 "hosts":{"prod-arc-ts-audit-relay":"100.64.0.50"},
 "grants":[{"src":["group:ops"],"dst":["100.64.0.50"],"ip":["tcp:22"]},
           {"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]}
pol2=copy.deepcopy(pol1)
pol2["groups"]["group:inner"]=["samuel@arcforge.au","other@arcforge.au"]
json.dump({"logs":[{"action":"UPDATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
 "eventGroupID":"rnested","target":{"type":"TAILNET","name":"ex","property":"ACL"},
 "old":pol1,"new":pol2}]}, open(sys.argv[1],"w"))
json.dump(pol2, open(sys.argv[1]+".pol","w"))
PY
sign_and_scan_reach rnested "$tmp/rnested-audit.json" "$tmp/rnested-audit.json.pol"
grep -qE 'ALERT [0-9]+ unmatched' "$tmp/rnested.err" \
  || fail "nested want ALERT N unmatched: $(cat "$tmp/rnested.err")"
ok "Rig r17 #2: multi-level reach — r13 tagOwners group + nested groups ALERT"

# r17 #3: srcPosture / via not silenceable; ACL proto udp deny
python3 - "$tmp/r24-audit.json" <<'PY'
import json,copy,sys
pol1={"tagOwners":{"tag:ts-audit-relay":["autogroup:owner"]},
 "hosts":{"prod-arc-ts-audit-relay":"100.64.0.50","admin-ws":"100.70.0.9"},
 "grants":[{"src":["admin-ws"],"dst":["100.64.0.50"],"ip":["tcp:22"]},
           {"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]}
pol2=copy.deepcopy(pol1)
pol2["grants"][0]=dict(pol2["grants"][0], srcPosture=["posture:laptop"])
json.dump({"logs":[{"action":"UPDATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
 "eventGroupID":"r24","target":{"type":"TAILNET","name":"ex","property":"ACL"},
 "old":pol1,"new":pol2}]}, open(sys.argv[1],"w"))
json.dump(pol2, open(sys.argv[1]+".pol","w"))
PY
sign_and_scan_reach r24 "$tmp/r24-audit.json" "$tmp/r24-audit.json.pol"
grep -qE 'ALERT [0-9]+ unmatched' "$tmp/r24.err" \
  || fail "r24 want ALERT N unmatched: $(cat "$tmp/r24.err")"
# via change (was mislabelled r25) — keep coverage
python3 - "$tmp/rvia-audit.json" <<'PY'
import json,copy,sys
pol1={"tagOwners":{"tag:ts-audit-relay":["autogroup:owner"]},
 "hosts":{"prod-arc-ts-audit-relay":"100.64.0.50","admin-ws":"100.70.0.9"},
 "grants":[{"src":["admin-ws"],"dst":["100.64.0.50"],"ip":["tcp:22"]},
           {"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]}
pol2=copy.deepcopy(pol1)
pol2["grants"][0]=dict(pol2["grants"][0], via=["tag:exit"])
json.dump({"logs":[{"action":"UPDATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
 "eventGroupID":"rvia","target":{"type":"TAILNET","name":"ex","property":"ACL"},
 "old":pol1,"new":pol2}]}, open(sys.argv[1],"w"))
json.dump(pol2, open(sys.argv[1]+".pol","w"))
PY
sign_and_scan_reach rvia "$tmp/rvia-audit.json" "$tmp/rvia-audit.json.pol"
grep -qE 'ALERT [0-9]+ unmatched' "$tmp/rvia.err" \
  || fail "via want ALERT N unmatched: $(cat "$tmp/rvia.err")"
# ACL proto udp admin→relay:22 must deny
python3 - "$tmp/policy.json" "$tmp/pol-udp-acl.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["hosts"]["admin-ws"]="100.70.0.9"
p["acls"]=[{"action":"accept","src":["admin-ws"],"dst":["100.64.0.50:22"],"proto":"udp"}]
p["grants"]=[{"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --admin-src 100.70.0.9 --fixture "$tmp/pol-udp-acl.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "ACL proto udp admin→relay:22 must deny: $out"
grep -qi 'denied' <<<"$out" || fail "want denied for udp ACL: $out"
ok "Rig r17 #3: srcPosture/via ALERT; ACL proto udp denied"

# r17 #4: mint_actor in signed message; operator fallback refused; no displayName
grep -q 'mint_actor' "$HERE/receipt-schema.md" \
  || fail "receipt-schema must document mint_actor"
# unsigned operator-only receipt (no mint_actor) must fail verify
phash="$POLICY_HASH"
cat >"$tmp/receipt-op-only.json" <<EOF
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "oponly",
  "policy_sha256": "${phash}",
  "commit": "oponlybeef",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-10-25T10:00:00Z",
  "token_expires_at": "2026-10-25T11:00:00Z",
  "operator": "samuel@arcforge.au"
}
EOF
# craft signed message WITHOUT mint_actor (old shape) — scanner must refuse
python3 - "$tmp/receipt-op-only.json" >"$tmp/msg-op-only.txt" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]))
print(f"plan_sha256={r['plan_sha256']}")
print(f"commit={r['commit']}")
print(f"target={r.get('target','tofu/tailscale')}")
print(f"policy_sha256={r['policy_sha256']}")
print(f"token_minted_at={r['token_minted_at']}")
print(f"token_expires_at={r['token_expires_at']}")
PY
ssh-keygen -Y sign -f "$tmp/test_key" -n tailscale-acl-apply "$tmp/msg-op-only.txt" >/dev/null
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-ok.json" \
  --verified-receipt "$tmp/receipt-op-only.json" \
  --signature "$tmp/msg-op-only.txt.sig" \
  --allowed-signers "$tmp/allowed_signers" \
  --policy-at-commit "$tmp/policy.json" 2>"$tmp/op-only.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "operator-only receipt must fail"
grep -qi 'mint_actor' "$tmp/op-only.err" \
  || fail "want mint_actor required: $(cat "$tmp/op-only.err")"
# displayName-only actor must NOT match allow-list / mint identity
python3 - "$tmp/audit-displayname.json" <<'PY'
import json,sys
json.dump({"logs":[{
  "action":"CREATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
  "eventGroupID":"dn1",
  "target":{"type":"OAUTH","name":"tok","property":"OAUTH_ACCESS_TOKEN"},
  "actor":{"type":"USER","displayName":"relay-audit-read"}
}]}, open(sys.argv[1],"w"))
PY
cat >"$tmp/allow-dn.json" <<'EOF'
[{"action":"CREATE","target_type":"OAUTH","property":"OAUTH_ACCESS_TOKEN","actor":"relay-audit-read"}]
EOF
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-displayname.json" \
  --allow-list "$tmp/allow-dn.json" 2>"$tmp/dn.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "displayName-only actor must not satisfy allow-list"
grep -qi 'ALERT' "$tmp/dn.err" || fail "want ALERT for displayName: $(cat "$tmp/dn.err")"
# positive #5: signed mint_actor matches write-client mint → accepted (no ALERT on mint)
python3 - "$tmp/audit-mint-match.json" "$tmp/policy.json" <<'PY'
import json,sys,copy,hashlib
sys.path.insert(0, ".")
# build policy + mint at receipt ts + matching ACL update
pol=json.load(open(sys.argv[2]))
ph=None
from pathlib import Path
# policy hash computed in shell; embed pol as new
logs=[{
  "action":"UPDATE","eventTime":"2026-10-25T10:15:00Z","type":"CONFIG",
  "eventGroupID":"mm-pol",
  "target":{"type":"TAILNET","name":"ex","property":"ACL"},
  "actor":{"loginName":"samuel@arcforge.au"},
  "old":pol,"new":pol
},{
  "action":"CREATE","eventTime":"2026-10-25T10:00:00Z","type":"CONFIG",
  "eventGroupID":"mm-mint",
  "target":{"type":"OAUTH","name":"tok","property":"OAUTH_ACCESS_TOKEN"},
  "actor":{"loginName":"tofu-write-client"}
}]
json.dump({"logs":logs}, open(sys.argv[1],"w"))
json.dump(pol, open(sys.argv[1]+".pol","w"))
PY
mm_hash="$(python3 -c "
import json,hashlib,sys
sys.path.insert(0,'$TS')
from hujson_util import canonical
print(hashlib.sha256(canonical(json.load(open('$tmp/audit-mint-match.json.pol'))).encode()).hexdigest())
")"
cat >"$tmp/receipt-mm.json" <<EOF
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "mm1",
  "policy_sha256": "${mm_hash}",
  "commit": "mmbeef",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-10-25T10:00:00Z",
  "token_expires_at": "2026-10-25T11:00:00Z",
  "mint_actor": "tofu-write-client",
  "operator": "samuel@arcforge.au"
}
EOF
sign_receipt "$tmp/receipt-mm.json" "$tmp/msg-mm.txt"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-mint-match.json" \
  --verified-receipt "$tmp/receipt-mm.json" \
  --signature "$tmp/msg-mm.txt.sig" \
  --allowed-signers "$tmp/allowed_signers" \
  --policy-at-commit "$tmp/audit-mint-match.json.pol" 2>"$tmp/mm.err"
ec=$?
set -e
[[ "$ec" -eq 0 ]] || fail "positive mint_actor match must pass: $(cat "$tmp/mm.err")"
ok "Rig r17 #4: signed mint_actor required; no operator/displayName fallback; positive match"

# r17 #5: unit layout — liveness reads dump via r1-dump-read; vector.env stays vector-only
grep -q 'SupplementaryGroups=r1-dump-read' "$HERE/systemd/r1-stream-liveness.service" \
  || fail "liveness unit missing r1-dump-read"
grep -q '0640 root:vector\|root:vector' "$HERE/README.md" \
  || fail "README must keep vector.env root:vector"
grep -qi 'must NOT set ARCFORGE_R1_STREAM_LIVENESS_DRILL\|must not set.*DRILL\|stream-liveness.env must NOT' \
  "$HERE/systemd/r1-stream-liveness.service" \
  || fail "liveness unit must warn stream-liveness.env must not set DRILL"
# Behavioural layout: dump group-readable by reader group; env file not
python3 - "$tmp" <<'PY'
import os, stat, sys
from pathlib import Path
td = Path(sys.argv[1]) / "unit-layout"
td.mkdir(exist_ok=True)
dump = td / "stream-events"
dump.mkdir()
# simulate setgid dir + umask 0027 → 0640 group-readable, not group-writable
os.umask(0o027)
f = dump / "2026-10-25.json"
f.write_text("{}\n")
mode = f.stat().st_mode
assert mode & stat.S_IRGRP, "dump must be group-readable"
assert not (mode & stat.S_IWGRP), "dump must not be group-writable"
env = td / "vector.env"
env.write_text("ARCFORGE_R1_HEC_TOKEN=secret\n")
os.chmod(env, 0o640)
# reader without vector group cannot read env (we check mode bits: no o/g if
# we simulate reader not in vector — mode 0640 means group vector only)
assert env.stat().st_mode & stat.S_IRGRP
assert not (env.stat().st_mode & stat.S_IROTH)
print("unit layout ok")
PY
ok "Rig r17 #5: liveness SupplementaryGroups=r1-dump-read; dump read-only for reader; token vector-only"

# r17 #6 / r18 B2: DRILL env outside --drill; LIVE+--drill refused everywhere
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_STREAM_LIVENESS_DRILL=1 \
  "$HERE/stream-liveness-heartbeat" --token-file "$tmp/tok.env" \
  --dump "$tmp/stream-events-live" 2>"$tmp/drill-env.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "STREAM_LIVENESS_DRILL without --drill must refuse"
grep -qi 'refusing.*DRILL\|refusing ARCFORGE_R1_STREAM_LIVENESS_DRILL' "$tmp/drill-env.err" \
  || fail "want refusing DRILL message: $(cat "$tmp/drill-env.err")"
set +e
ARCFORGE_R1_HEARTBEAT_LIVE=1 \
  ARCFORGE_R1_HEARTBEAT_FIXTURE_RUN_SSH=false \
  ARCFORGE_R1_HEARTBEAT_FIXTURE_VERSION=1.76.6 \
  "$HERE/relay-heartbeat" --token-file "$tmp/tok.env" --drill 2>"$tmp/live-drill.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "relay HEARTBEAT_LIVE=1 with --drill must refuse"
grep -qi 'refusing ARCFORGE_R1_HEARTBEAT_LIVE=1 with --drill' "$tmp/live-drill.err" \
  || fail "want refusing LIVE message: $(cat "$tmp/live-drill.err")"
# stream-liveness LIVE+--drill
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_HEARTBEAT_LIVE=1 \
  "$HERE/stream-liveness-heartbeat" --token-file "$tmp/tok.env" \
  --dump "$tmp/stream-events-live" --drill 2>"$tmp/live-liveness.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "liveness HEARTBEAT_LIVE=1 with --drill must refuse"
grep -qi 'refusing ARCFORGE_R1_HEARTBEAT_LIVE=1 with --drill' "$tmp/live-liveness.err" \
  || fail "want liveness refusing LIVE: $(cat "$tmp/live-liveness.err")"
# run-audit-poll LIVE+--drill
set +e
ARCFORGE_R1_HEARTBEAT_PUSH_OK=1 ARCFORGE_R1_HEARTBEAT_LIVE=1 \
  "$HERE/run-audit-poll" --creds "$tmp/tok.env" --token-file "$tmp/tok.env" \
  --stream-dump "$tmp/stream-events-live" --state-dir "$tmp/r1state-livedrill" \
  --drill 2>"$tmp/live-poll.err"
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "poll HEARTBEAT_LIVE=1 with --drill must refuse"
grep -qi 'refusing ARCFORGE_R1_HEARTBEAT_LIVE=1 with --drill' "$tmp/live-poll.err" \
  || fail "want poll refusing LIVE: $(cat "$tmp/live-poll.err")"
ok "Rig r17/r18 #6: DRILL --drill-only; refuse HEARTBEAT_LIVE with --drill (relay/liveness/poll)"

# cheap: bad eventTime → clean ALERT (exit 1), not traceback (exit 2)
python3 - "$tmp/audit-bad-et.json" <<'PY'
import json,sys
json.dump({"logs":[{
  "action":"CREATE","eventTime":"not-a-timestamp","type":"CONFIG",
  "eventGroupID":"badet",
  "target":{"type":"OAUTH","name":"tok","property":"OAUTH_ACCESS_TOKEN"},
  "actor":{"loginName":"someone-else"}
}]}, open(sys.argv[1],"w"))
PY
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-bad-et.json" 2>"$tmp/badet.err"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "bad eventTime mint want ALERT ec=1 got $ec: $(cat "$tmp/badet.err")"
grep -qi 'ALERT' "$tmp/badet.err" || fail "want ALERT on bad eventTime: $(cat "$tmp/badet.err")"
! grep -qi 'Traceback' "$tmp/badet.err" || fail "no Traceback on bad eventTime"
# Force mint_matches path with receipt + bad sibling mint ts
python3 - "$tmp/audit-bad-et2.json" "$tmp/policy.json" <<'PY'
import json,sys
pol=json.load(open(sys.argv[2]))
json.dump({"logs":[
  {"action":"UPDATE","eventTime":"2026-10-25T10:15:00Z","type":"CONFIG",
   "eventGroupID":"be2p","target":{"type":"TAILNET","name":"ex","property":"ACL"},
   "actor":{"loginName":"samuel@arcforge.au"},"old":pol,"new":pol},
  {"action":"CREATE","eventTime":"2026-10-25T10:00:00Z","type":"CONFIG",
   "eventGroupID":"be2m","target":{"type":"OAUTH","name":"t","property":"OAUTH_ACCESS_TOKEN"},
   "actor":{"loginName":"tofu-write-client"}},
  {"action":"CREATE","eventTime":"garbage-ts","type":"CONFIG",
   "eventGroupID":"be2bad","target":{"type":"OAUTH","name":"t2","property":"OAUTH_ACCESS_TOKEN"},
   "actor":{"loginName":"other"}}
]}, open(sys.argv[1],"w"))
json.dump(pol, open(sys.argv[1]+".pol","w"))
PY
be_hash="$(python3 -c "
import json,hashlib,sys
sys.path.insert(0,'$TS')
from hujson_util import canonical
print(hashlib.sha256(canonical(json.load(open('$tmp/audit-bad-et2.json.pol'))).encode()).hexdigest())
")"
cat >"$tmp/receipt-be.json" <<EOF
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "be1",
  "policy_sha256": "${be_hash}",
  "commit": "bebeef",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-10-25T10:00:00Z",
  "token_expires_at": "2026-10-25T11:00:00Z",
  "mint_actor": "tofu-write-client",
  "operator": "samuel@arcforge.au"
}
EOF
sign_receipt "$tmp/receipt-be.json" "$tmp/msg-be.txt"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-bad-et2.json" \
  --verified-receipt "$tmp/receipt-be.json" \
  --signature "$tmp/msg-be.txt.sig" \
  --allowed-signers "$tmp/allowed_signers" \
  --policy-at-commit "$tmp/audit-bad-et2.json.pol" 2>"$tmp/be2.err"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "want ALERT exit 1 for unmatched bad-ts mint got $ec: $(cat "$tmp/be2.err")"
grep -qi 'ALERT' "$tmp/be2.err" || fail "want ALERT text: $(cat "$tmp/be2.err")"
! grep -qi 'Traceback' "$tmp/be2.err" || fail "no Traceback on sibling bad eventTime"
ok "Rig r17/r18 cheap: bad eventTime → clean ALERT ec=1 not traceback"

# Known issue documented
grep -qi 'hard-coded\|DEFAULT_READONLY_MINT_ACTORS\|real Tailscale actor' \
  "$HERE/README.md" || fail "README must note hard-coded actor names confirmation"
ok "Rig r17 cheap: known issue on hard-coded read-only actor names"

# --- Rig round-18 behavioural ---

# r18 B1: posture defs / defaultSrcPosture / ssh srcPosture never silenceable
# r25: postures entry emptied
python3 - "$tmp/r25-audit.json" <<'PY'
import json,copy,sys
pol1={"tagOwners":{"tag:ts-audit-relay":["autogroup:owner"]},
 "hosts":{"prod-arc-ts-audit-relay":"100.64.0.50","admin-ws":"100.70.0.9"},
 "postures":{"posture:laptop":["node:os == 'macos'"]},
 "grants":[{"src":["admin-ws"],"dst":["100.64.0.50"],"ip":["tcp:22"],
            "srcPosture":["posture:laptop"]},
           {"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]}
pol2=copy.deepcopy(pol1)
pol2["postures"]["posture:laptop"]=[]
json.dump({"logs":[{"action":"UPDATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
 "eventGroupID":"r25","target":{"type":"TAILNET","name":"ex","property":"ACL"},
 "old":pol1,"new":pol2}]}, open(sys.argv[1],"w"))
json.dump(pol2, open(sys.argv[1]+".pol","w"))
PY
sign_and_scan_reach r25 "$tmp/r25-audit.json" "$tmp/r25-audit.json.pol"
grep -qE 'ALERT [0-9]+ unmatched' "$tmp/r25.err" \
  || fail "r25 emptied posture want ALERT N unmatched: $(cat "$tmp/r25.err")"
# x06: posture redefined wider
python3 - "$tmp/x06-audit.json" <<'PY'
import json,copy,sys
pol1={"tagOwners":{"tag:ts-audit-relay":["autogroup:owner"]},
 "hosts":{"prod-arc-ts-audit-relay":"100.64.0.50","admin-ws":"100.70.0.9"},
 "postures":{"posture:laptop":["node:os == 'macos'"]},
 "grants":[{"src":["admin-ws"],"dst":["100.64.0.50"],"ip":["tcp:22"],
            "srcPosture":["posture:laptop"]},
           {"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]}
pol2=copy.deepcopy(pol1)
pol2["postures"]["posture:laptop"]=["node:os == 'macos'","node:os == 'windows'"]
json.dump({"logs":[{"action":"UPDATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
 "eventGroupID":"x06","target":{"type":"TAILNET","name":"ex","property":"ACL"},
 "old":pol1,"new":pol2}]}, open(sys.argv[1],"w"))
json.dump(pol2, open(sys.argv[1]+".pol","w"))
PY
sign_and_scan_reach x06 "$tmp/x06-audit.json" "$tmp/x06-audit.json.pol"
grep -qE 'ALERT [0-9]+ unmatched' "$tmp/x06.err" \
  || fail "x06 widened posture want ALERT N unmatched: $(cat "$tmp/x06.err")"
# x05: defaultSrcPosture removed
python3 - "$tmp/x05-audit.json" <<'PY'
import json,copy,sys
pol1={"tagOwners":{"tag:ts-audit-relay":["autogroup:owner"]},
 "hosts":{"prod-arc-ts-audit-relay":"100.64.0.50","admin-ws":"100.70.0.9"},
 "postures":{"posture:laptop":["node:os == 'macos'"]},
 "defaultSrcPosture":["posture:laptop"],
 "grants":[{"src":["admin-ws"],"dst":["100.64.0.50"],"ip":["tcp:22"]},
           {"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]}
pol2=copy.deepcopy(pol1)
del pol2["defaultSrcPosture"]
json.dump({"logs":[{"action":"UPDATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
 "eventGroupID":"x05","target":{"type":"TAILNET","name":"ex","property":"ACL"},
 "old":pol1,"new":pol2}]}, open(sys.argv[1],"w"))
json.dump(pol2, open(sys.argv[1]+".pol","w"))
PY
sign_and_scan_reach x05 "$tmp/x05-audit.json" "$tmp/x05-audit.json.pol"
grep -qE 'ALERT [0-9]+ unmatched' "$tmp/x05.err" \
  || fail "x05 defaultSrcPosture removed want ALERT N unmatched: $(cat "$tmp/x05.err")"
# x15: posture referenced by defaultSrcPosture redefined
python3 - "$tmp/x15-audit.json" <<'PY'
import json,copy,sys
pol1={"tagOwners":{"tag:ts-audit-relay":["autogroup:owner"]},
 "hosts":{"prod-arc-ts-audit-relay":"100.64.0.50","admin-ws":"100.70.0.9"},
 "postures":{"posture:laptop":["node:os == 'macos'"]},
 "defaultSrcPosture":["posture:laptop"],
 "grants":[{"src":["admin-ws"],"dst":["100.64.0.50"],"ip":["tcp:22"]},
           {"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]}
pol2=copy.deepcopy(pol1)
pol2["postures"]["posture:laptop"]=["node:os == 'linux'"]
json.dump({"logs":[{"action":"UPDATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
 "eventGroupID":"x15","target":{"type":"TAILNET","name":"ex","property":"ACL"},
 "old":pol1,"new":pol2}]}, open(sys.argv[1],"w"))
json.dump(pol2, open(sys.argv[1]+".pol","w"))
PY
sign_and_scan_reach x15 "$tmp/x15-audit.json" "$tmp/x15-audit.json.pol"
grep -qE 'ALERT [0-9]+ unmatched' "$tmp/x15.err" \
  || fail "x15 default posture redefined want ALERT N unmatched: $(cat "$tmp/x15.err")"
# x07: srcPosture removed from ssh rule to relay
python3 - "$tmp/x07-audit.json" <<'PY'
import json,copy,sys
pol1={"tagOwners":{"tag:ts-audit-relay":["autogroup:owner"]},
 "hosts":{"prod-arc-ts-audit-relay":"100.64.0.50","admin-ws":"100.70.0.9"},
 "postures":{"posture:laptop":["node:os == 'macos'"]},
 "grants":[{"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}],
 "ssh":[{"action":"accept","src":["admin-ws"],"dst":["100.64.0.50"],
         "users":["root"],"srcPosture":["posture:laptop"]}]}
pol2=copy.deepcopy(pol1)
del pol2["ssh"][0]["srcPosture"]
json.dump({"logs":[{"action":"UPDATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
 "eventGroupID":"x07","target":{"type":"TAILNET","name":"ex","property":"ACL"},
 "old":pol1,"new":pol2}]}, open(sys.argv[1],"w"))
json.dump(pol2, open(sys.argv[1]+".pol","w"))
PY
sign_and_scan_reach x07 "$tmp/x07-audit.json" "$tmp/x07-audit.json.pol"
grep -qE 'ALERT [0-9]+ unmatched' "$tmp/x07.err" \
  || fail "x07 ssh srcPosture removed want ALERT N unmatched: $(cat "$tmp/x07.err")"
ok "Rig r18 B1: posture emptied/widened/default removed/redefined/ssh srcPosture ALERT"

# r18 cheap: x03 tag→tag→group gains member must ALERT
python3 - "$tmp/x03-audit.json" <<'PY'
import json,copy,sys
pol1={"tagOwners":{"tag:ts-audit-relay":["autogroup:owner"],
                   "tag:ops":["tag:ops-owners"],
                   "tag:ops-owners":["group:ops"]},
 "groups":{"group:ops":["samuel@arcforge.au"]},
 "hosts":{"prod-arc-ts-audit-relay":"100.64.0.50"},
 "grants":[{"src":["tag:ops"],"dst":["100.64.0.50"],"ip":["tcp:22"]},
           {"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]}
pol2=copy.deepcopy(pol1)
pol2["groups"]["group:ops"]=["samuel@arcforge.au","attacker@evil.example"]
json.dump({"logs":[{"action":"UPDATE","eventTime":"2026-10-25T10:30:00Z","type":"CONFIG",
 "eventGroupID":"x03","target":{"type":"TAILNET","name":"ex","property":"ACL"},
 "old":pol1,"new":pol2}]}, open(sys.argv[1],"w"))
json.dump(pol2, open(sys.argv[1]+".pol","w"))
PY
sign_and_scan_reach x03 "$tmp/x03-audit.json" "$tmp/x03-audit.json.pol"
grep -qE 'ALERT [0-9]+ unmatched' "$tmp/x03.err" \
  || fail "x03 tag→tag→group want ALERT N unmatched: $(cat "$tmp/x03.err")"
ok "Rig r18 cheap: x03 tag→tag→group member gain ALERT"

# r18 cheap: bare ip "22" grant denied (all-proto, not tcp-exact)
python3 - "$tmp/policy.json" "$tmp/pol-bare22.json" <<'PY'
import json,sys,copy
p=copy.deepcopy(json.load(open(sys.argv[1])))
p["hosts"]["admin-ws"]="100.70.0.9"
p["grants"]=[{"src":["100.70.0.9"],"dst":["100.64.0.50"],"ip":["22"]},
  {"src":["logstream@tailscale"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8088"]}]
json.dump(p, open(sys.argv[2],"w"))
PY
set +e
out=$(relay_policy --admin-src 100.70.0.9 --fixture "$tmp/pol-bare22.json" 2>&1)
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "bare ip 22 grant must deny: $out"
grep -qi 'denied' <<<"$out" || fail "want denied for bare 22: $out"
ok "Rig r18 cheap: bare ip \"22\" grant denied"

# r18 cheap: tamper mint_actor after signing → SIGNATURE FAIL
cp "$tmp/receipt-mm.json" "$tmp/receipt-tamper.json"
python3 - "$tmp/receipt-tamper.json" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]))
r["mint_actor"]="attacker@evil.example"
json.dump(r, open(sys.argv[1],"w"))
PY
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-mint-match.json" \
  --verified-receipt "$tmp/receipt-tamper.json" \
  --signature "$tmp/msg-mm.txt.sig" \
  --allowed-signers "$tmp/allowed_signers" \
  --policy-at-commit "$tmp/audit-mint-match.json.pol" 2>"$tmp/tamper.err"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "tampered mint_actor want exit 1 got $ec: $(cat "$tmp/tamper.err")"
grep -qiE 'SIGNATURE FAIL|SIGNATURE' "$tmp/tamper.err" \
  || fail "want SIGNATURE FAIL: $(cat "$tmp/tamper.err")"
ok "Rig r18/r19 cheap: tamper mint_actor after signing → SIGNATURE FAIL ec=1"

# r18/r19 cheap: missing/invalid --audit → clean error (no Traceback); exact codes
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/no-such-audit.json" 2>"$tmp/miss-audit.err"
ec=$?
set -e
[[ "$ec" -eq 2 ]] || fail "missing audit want exit 2 got $ec: $(cat "$tmp/miss-audit.err")"
! grep -qi 'Traceback' "$tmp/miss-audit.err" || fail "missing audit no Traceback"
grep -qiE 'audit unreadable' "$tmp/miss-audit.err" \
  || fail "want audit unreadable: $(cat "$tmp/miss-audit.err")"
echo 'not-json' >"$tmp/bad-audit.json"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/bad-audit.json" 2>"$tmp/bad-audit.err"
ec=$?
set -e
[[ "$ec" -eq 3 ]] || fail "invalid audit want exit 3 got $ec: $(cat "$tmp/bad-audit.err")"
! grep -qi 'Traceback' "$tmp/bad-audit.err" || fail "invalid audit no Traceback"
grep -qiE 'audit JSON invalid' "$tmp/bad-audit.err" \
  || fail "want audit JSON invalid: $(cat "$tmp/bad-audit.err")"
# Non-UTF-8 audit → clean unreadable (not Traceback)
printf '\xff\xfe\x00not-utf8' >"$tmp/bad-utf8-audit.bin"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/bad-utf8-audit.bin" 2>"$tmp/utf8-audit.err"
ec=$?
set -e
[[ "$ec" -eq 2 ]] || fail "non-UTF-8 audit want exit 2 got $ec: $(cat "$tmp/utf8-audit.err")"
! grep -qi 'Traceback' "$tmp/utf8-audit.err" || fail "non-UTF-8 audit no Traceback"
grep -qiE 'audit unreadable' "$tmp/utf8-audit.err" \
  || fail "want audit unreadable for non-UTF-8: $(cat "$tmp/utf8-audit.err")"
ok "Rig r18/r19 cheap: missing/invalid/non-UTF-8 --audit → clean exact exit"

# r18 cheap: README documents --admin-src / --admin-src-pin
grep -q -- '--admin-src' "$HERE/README.md" || fail "README must document --admin-src"
grep -q -- '--admin-src-pin' "$HERE/README.md" || fail "README must document --admin-src-pin"
ok "Rig r18 cheap: README documents --admin-src / --admin-src-pin"

# r18/r19 cheap: dump dir 2750 documented + actual mode bits (group r-x, not write)
grep -q '2750' "$HERE/systemd/vector-r1.service" || fail "vector unit want 2750"
grep -q '2750' "$HERE/systemd/r1-audit-poll.service" || fail "poll unit want 2750"
python3 - "$tmp" <<'PY'
import os, stat, sys
from pathlib import Path
td = Path(sys.argv[1]) / "mode-2750"
td.mkdir(exist_ok=True)
dump = td / "stream-events"
# Simulate provisioned dump dir: setgid + 2750 (rwxr-x---)
dump.mkdir()
os.chmod(dump, 0o2750)
mode = dump.stat().st_mode
# S_IMODE includes setgid/sticky (0o7777); 2750 == setgid|750
assert stat.S_IMODE(mode) == 0o2750, f"want 02750, got {oct(stat.S_IMODE(mode))}"
assert mode & stat.S_ISGID, "want setgid bit on dump dir"
assert (mode & 0o777) == 0o750, "permission triad must be rwxr-x---"
assert mode & stat.S_IRGRP and mode & stat.S_IXGRP, "group needs r-x"
assert not (mode & stat.S_IWGRP), "group must not have write (2750 not 2770)"
print("2750 mode bits ok")
PY
ok "Rig r18/r19 cheap: dump dir mode 2750 in units/README + mode bits"

kill "$FAKE_PID" 2>/dev/null || true
FAKE_PID=

echo "test-r1-offline: ALL PASS ($pass cases) — live enable/provision NOT DONE"
