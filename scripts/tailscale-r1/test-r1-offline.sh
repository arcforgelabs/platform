#!/usr/bin/env bash
# Offline tests for R1 round-5 / Ark relay policy (no live / no provision).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TS="$(cd "$HERE/../tailscale" && pwd)"
export PYTHONPATH="$TS${PYTHONPATH:+:$PYTHONPATH}"
tmp="$(mktemp -d)"
# shellcheck disable=SC2064
trap 'rm -rf "$tmp"' EXIT

pass=0
fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "OK: $*"; pass=$((pass + 1)); }

# --- test SSH key for mandatory signatures ---
ssh-keygen -t ed25519 -N '' -f "$tmp/test_key" -C r1-test >/dev/null
# allowed_signers: identity samuel, namespace tailscale-acl-apply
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
    "relay-alias": "100.64.0.50"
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

# Sign window-bound message
python3 - "$tmp/receipt.json" >"$tmp/msg.txt" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]))
print(f"plan_sha256={r['plan_sha256']}")
print(f"commit={r['commit']}")
print(f"target={r.get('target','tofu/tailscale')}")
print(f"policy_sha256={r['policy_sha256']}")
print(f"token_minted_at={r['token_minted_at']}")
print(f"token_expires_at={r['token_expires_at']}")
PY
ssh-keygen -Y sign -f "$tmp/test_key" -n tailscale-acl-apply "$tmp/msg.txt" >/dev/null
# produces msg.txt.sig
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
  --signature "$SIG" --allowed-signers "$tmp/allowed_signers"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "out-of-window event should not match got $ec"
ok "rejects out-of-window (September) event"

# Allow-list validation
echo '[{}]' >"$tmp/bad-allow.json"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-ok.json" --allow-list "$tmp/bad-allow.json"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "empty allow rule should fail"
ok "rejects empty allow-list rule"

echo '[{"action":"UPDATE"}]' >"$tmp/bad-allow2.json"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-ok.json" --allow-list "$tmp/bad-allow2.json"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "action-only allow rule should fail"
ok "rejects action-only allow-list rule"

# Non-object target → exit 3
echo '{"logs":[{"action":"UPDATE","eventTime":"t","target":"nope"}]}' >"$tmp/bad-target.json"
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/bad-target.json"
ec=$?
set -e
[[ "$ec" -eq 3 ]] || fail "non-object target want 3 got $ec"
ok "non-object target exit 3"

# Same eventGroupID token mint still alerts (no group-only exempt)
cat >"$tmp/audit-group.json" <<'EOF'
{"logs":[
  {"action":"UPDATE","eventTime":"2026-10-25T10:15:00Z","eventGroupID":"g-policy-1",
   "target":{"type":"TAILNET","name":"example.com","property":"ACL"},"new":{}},
  {"action":"CREATE","eventTime":"2026-10-25T10:15:01Z","eventGroupID":"g-policy-1",
   "target":{"type":"API_KEY","name":"OAuth access token"},"new":{}}
]}
EOF
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-group.json"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "token mint in same group should still alert"
ok "no eventGroupID-only exemption"

# Policy test baseline OK + logstream
"$HERE/test-relay-policy.py" --fixture "$tmp/policy.json" --require-logstream
ok "policy test OK with logstream@tailscale"

# autogroup:tagged as src in grants
cat >"$tmp/pol-tagged.json" <<'EOF'
{
  "tagOwners": {"tag:gateway":["autogroup:owner"],"tag:ts-audit-relay":["autogroup:owner"],"tag:monitoring":["autogroup:owner"]},
  "hosts": {"prod-arc-ts-audit-relay":"100.64.0.50"},
  "grants": [{"src":["autogroup:tagged"],"dst":["tag:ts-audit-relay"],"ip":["tcp:22"]}]
}
EOF
set +e
"$HERE/test-relay-policy.py" --fixture "$tmp/pol-tagged.json"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "autogroup:tagged src should fail"
ok "catches autogroup:tagged as src"

# autogroup:tagged as dst
cat >"$tmp/pol-tagged-dst.json" <<'EOF'
{
  "tagOwners": {"tag:gateway":["autogroup:owner"],"tag:ts-audit-relay":["autogroup:owner"],"tag:monitoring":["autogroup:owner"]},
  "hosts": {"prod-arc-ts-audit-relay":"100.64.0.50"},
  "grants": [{"src":["tag:gateway"],"dst":["autogroup:tagged"],"ip":["tcp:22"]}]
}
EOF
set +e
"$HERE/test-relay-policy.py" --fixture "$tmp/pol-tagged-dst.json"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "autogroup:tagged dst should fail"
ok "catches autogroup:tagged as dst"

# relay IP as dst
cat >"$tmp/pol-ip.json" <<'EOF'
{
  "tagOwners": {"tag:gateway":["autogroup:owner"],"tag:ts-audit-relay":["autogroup:owner"],"tag:monitoring":["autogroup:owner"]},
  "hosts": {"prod-arc-ts-audit-relay":"100.64.0.50"},
  "grants": [{"src":["tag:gateway"],"dst":["100.64.0.50"],"ip":["tcp:22"]}]
}
EOF
set +e
"$HERE/test-relay-policy.py" --fixture "$tmp/pol-ip.json"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "relay IP dst should fail"
ok "catches relay IP destination"

# host alias same IP
cat >"$tmp/pol-alias.json" <<'EOF'
{
  "tagOwners": {"tag:gateway":["autogroup:owner"],"tag:ts-audit-relay":["autogroup:owner"],"tag:monitoring":["autogroup:owner"]},
  "hosts": {"prod-arc-ts-audit-relay":"100.64.0.50","relay-alias":"100.64.0.50"},
  "grants": [{"src":["tag:gateway"],"dst":["relay-alias"],"ip":["tcp:22"]}]
}
EOF
set +e
"$HERE/test-relay-policy.py" --fixture "$tmp/pol-alias.json"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "alias dst should fail"
ok "catches host alias to relay IP"

# monitoring → 8686
cat >"$tmp/pol-mon.json" <<'EOF'
{
  "tagOwners": {"tag:gateway":["autogroup:owner"],"tag:ts-audit-relay":["autogroup:owner"],"tag:monitoring":["autogroup:owner"]},
  "hosts": {"prod-arc-ts-audit-relay":"100.64.0.50"},
  "grants": [{"src":["tag:monitoring"],"dst":["tag:ts-audit-relay"],"ip":["tcp:8686"]}]
}
EOF
set +e
"$HERE/test-relay-policy.py" --fixture "$tmp/pol-mon.json"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "monitoring 8686 should fail"
ok "catches tag:monitoring → 8686"

# push-receipt: https pin + signature required + scopes
cat >"$tmp/tok.env" <<'EOF'
GRAFANA_LOKI_USER=123
GRAFANA_LOKI_TOKEN=glc_write_only_test
GRAFANA_LOKI_SCOPES=logs:write
EOF
chmod 600 "$tmp/tok.env"
export ARCFORGE_R1_RECEIPT_PUSH_OK=1
"$HERE/push-receipt-grafana" --receipt "$tmp/receipt.json" --signature "$SIG" \
  --token-file "$tmp/tok.env" \
  --endpoint 'https://logs-prod-us-central1.grafana.net/loki/api/v1/push'
ok "push-receipt dry-run with signature"

set +e
"$HERE/push-receipt-grafana" --receipt "$tmp/receipt.json" --signature "$SIG" \
  --token-file "$tmp/tok.env" --endpoint 'http://logs-prod.grafana.net/loki/api/v1/push'
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "http endpoint should fail"
ok "push-receipt refuses non-https"

set +e
"$HERE/push-receipt-grafana" --receipt "$tmp/receipt.json" --signature "$SIG" \
  --token-file "$tmp/tok.env" --endpoint 'https://evil.example/loki/api/v1/push'
ec=$?
set -e
[[ "$ec" -ne 0 ]] || fail "non-grafana host should fail"
ok "push-receipt pins *.grafana.net"

# Heartbeats dry-run
export ARCFORGE_R1_HEARTBEAT_PUSH_OK=1
"$HERE/drift-job-heartbeat" --token-file "$tmp/tok.env" \
  --endpoint 'https://logs-prod-us-central1.grafana.net/loki/api/v1/push' --stamp "$tmp/hb"
ok "drift-job-heartbeat dry-run"
"$HERE/relay-heartbeat" --token-file "$tmp/tok.env" \
  --endpoint 'https://logs-prod-us-central1.grafana.net/loki/api/v1/push'
ok "relay-heartbeat dry-run"

# Docs recommend option (i)
grep -q 'Rig + Ark pick' "$HERE/../../docs/tailscale-r1-detection-relay.md" || fail "docs missing Rig+Ark pick"
grep -qi 'separate-account' "$HERE/../../docs/tailscale-r1-detection-relay.md" || fail "docs missing separate-account"
grep -qi 'prod-monitoring fail' "$HERE/../../docs/tailscale-r1-detection-relay.md" || fail "docs missing prod-monitoring fails"
ok "docs: Rig+Ark pick separate-account Nanode"

echo "test-r1-offline: ALL PASS ($pass cases) — live enable/provision NOT DONE"
