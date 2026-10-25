#!/usr/bin/env bash
# Offline tests for R1 (no live Grafana / Tailscale / provisioning).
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

# Canonical policy used as "at commit" and as event.new
cat >"$tmp/policy.json" <<'EOF'
{
  "tagOwners": {
    "tag:gateway": ["autogroup:owner"],
    "tag:ts-audit-relay": ["autogroup:owner"],
    "tag:openclaw-gateway": ["autogroup:owner"]
  },
  "hosts": { "prod-arc-ts-audit-relay": "100.64.0.50" },
  "grants": [
    {"src": ["tag:gateway"], "dst": ["tag:workstation"], "ip": ["tcp:22"]}
  ]
}
EOF
POLICY_HASH="$(python3 -c "
import json,hashlib,sys
sys.path.insert(0,'$TS')
from hujson_util import canonical
p=json.load(open('$tmp/policy.json'))
print(hashlib.sha256(canonical(p).encode()).hexdigest())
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

# Real audit shape: action/eventTime/target/old/new — new is the policy object
python3 - "$tmp/policy.json" "$tmp/audit-ok.json" <<'PY'
import json, sys
pol = json.load(open(sys.argv[1]))
out = {
  "version": "1.1",
  "tailnetId": "example.com",
  "logs": [
    {
      "action": "UPDATE",
      "eventTime": "2026-10-25T10:15:00.000000000Z",
      "type": "CONFIG",
      "eventGroupID": "g-policy-1",
      "origin": "API",
      "actor": {"type": "USER", "loginName": "samuel@arcforge.au"},
      "target": {"type": "TAILNET", "name": "example.com", "property": "ACL"},
      "old": {"grants": []},
      "new": pol,
    }
  ],
}
json.dump(out, open(sys.argv[2], "w"))
PY

"$HERE/match-receipt-to-audit.py" \
  --receipt "$tmp/receipt.json" \
  --audit "$tmp/audit-ok.json" \
  --policy-at-commit "$tmp/policy.json"
ok "match real audit new↔policy-at-commit"

# signature_present alone must not pass as verification
cat >"$tmp/receipt-stub-sig.json" <<EOF
$(python3 -c "import json; r=json.load(open('$tmp/receipt.json')); r['signature_present']=True; print(json.dumps(r))")
EOF
set +e
"$HERE/match-receipt-to-audit.py" \
  --receipt "$tmp/receipt-stub-sig.json" \
  --audit "$tmp/audit-ok.json" \
  --policy-at-commit "$tmp/policy.json"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "signature_present stub should fail got $ec"
ok "rejects signature_present without real verify"

# Unmatched OAuth create anytime → alert
cat >"$tmp/audit-oauth.json" <<'EOF'
{
  "logs": [
    {
      "action": "CREATE",
      "eventTime": "2026-10-25T12:00:00Z",
      "type": "CONFIG",
      "eventGroupID": "g-oauth",
      "target": {"type": "API_KEY", "name": "OAuth access token"},
      "new": {"expires": "…"}
    }
  ]
}
EOF
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-oauth.json"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "oauth create should alert got $ec"
ok "unmatched OAuth create alerts (any time)"

# Matched group exempt
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-ok.json" --matched-event-group-id g-policy-1
ok "matched eventGroupID exempt from unmatched scan"

# Empty allow-list still alerts on logstream delete
cat >"$tmp/audit-logstream.json" <<'EOF'
{"logs":[{"action":"DELETE","eventTime":"2026-10-25T13:00:00Z","type":"CONFIG","eventGroupID":"g-ls","target":{"type":"LOGSTREAM","name":"endpoint"}}]}
EOF
set +e
"$HERE/scan-unmatched-audit.py" --audit "$tmp/audit-logstream.json"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "logstream delete should alert"
ok "logstream delete alerts"

# post-apply-drift-check runs real diff-policy — match
mkdir -p "$tmp/export"
cp "$tmp/policy.json" "$tmp/export/policy.live.json"
printf '%s\n' '# name	tags	addresses' 'prod-arc-haven	tag:openclaw-gateway	1' >"$tmp/export/devices.live.tsv"
"$HERE/post-apply-drift-check" --receipt "$tmp/receipt.json" --export "$tmp/export" --policy-at-commit "$tmp/policy.json"
ok "post-apply-drift-check OK when equal"

# Differ → fail
echo '{ "tagOwners": {"tag:gateway":["autogroup:owner"],"tag:openclaw-gateway":["autogroup:owner"],"tag:ts-audit-relay":["autogroup:owner"]}, "hosts":{"prod-arc-ts-audit-relay":"100.64.0.50"}, "grants": [] }' >"$tmp/policy-other.json"
# live has grants, other does not — wait, live is policy.json with grants; other empty grants
set +e
"$HERE/post-apply-drift-check" --receipt "$tmp/receipt.json" --export "$tmp/export" --policy-at-commit "$tmp/policy-other.json"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "drift-check should fail on differ got $ec"
ok "post-apply-drift-check fails when policies differ"

# push-receipt dry-run + gateway refuse
cat >"$tmp/tok.env" <<'EOF'
GRAFANA_LOKI_USER=123
GRAFANA_LOKI_TOKEN=glc_write_only_test
EOF
chmod 600 "$tmp/tok.env"
export ARCFORGE_R1_RECEIPT_PUSH_OK=1
"$HERE/push-receipt-grafana" --receipt "$tmp/receipt.json" --token-file "$tmp/tok.env" \
  --endpoint https://logs-prod.grafana.net/loki/api/v1/push
ok "push-receipt dry-run"

# Simulate gateway hostname via fake hostname is hard; unit-test the case pattern in python
python3 - <<'PY'
import re
def refuse(h):
    return bool(re.match(r'^(prod-forge-gateway|prod-forge-gateway\..*|prod-forge-gateway-.*)$', h))
assert refuse("prod-forge-gateway")
assert refuse("prod-forge-gateway-95704b80")
assert refuse("prod-forge-gateway-d2a67c04")
assert not refuse("samuel-workstation")
print("gateway hostname refuse patterns OK")
PY
ok "gateway hostname patterns include prod-forge-gateway-*"

# Policy test: fail without policy
set +e
"$HERE/test-relay-policy.py"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "no policy should fail got $ec"
ok "policy test fails without --policy"

# Policy test OK
"$HERE/test-relay-policy.py" --fixture "$tmp/policy.json"
ok "policy test denies gateway→relay"

# SSH grant would fail
python3 - <<'PY' >"$tmp/policy-ssh.json"
import json
p=json.load(open("/tmp/x")) if False else None
PY
cat >"$tmp/policy-ssh.json" <<'EOF'
{
  "tagOwners": {"tag:gateway": ["autogroup:owner"], "tag:ts-audit-relay": ["autogroup:owner"]},
  "hosts": {"prod-arc-ts-audit-relay": "100.64.0.50"},
  "grants": [],
  "ssh": [{"action": "check", "src": ["tag:gateway"], "dst": ["tag:ts-audit-relay"], "users": ["autogroup:nonroot"]}]
}
EOF
set +e
"$HERE/test-relay-policy.py" --fixture "$tmp/policy-ssh.json"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "ssh block should fail got $ec"
ok "policy test catches ssh to relay"

# Vector port 8686 open fails
cat >"$tmp/policy-vec.json" <<'EOF'
{
  "tagOwners": {"tag:gateway": ["autogroup:owner"], "tag:ts-audit-relay": ["autogroup:owner"]},
  "hosts": {"prod-arc-ts-audit-relay": "100.64.0.50"},
  "grants": [{"src": ["tag:gateway"], "dst": ["tag:ts-audit-relay"], "ip": ["tcp:8686"]}]
}
EOF
set +e
"$HERE/test-relay-policy.py" --fixture "$tmp/policy-vec.json"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "8686 should fail"
ok "policy test catches Vector 8686"

# Heartbeat stamp
"$HERE/drift-job-heartbeat" --stamp "$tmp/hb"
grep -q 'job=tailscale-drift-check' "$tmp/hb" || fail "heartbeat stamp"
ok "drift-job-heartbeat stamp"

echo "test-r1-offline: ALL PASS ($pass cases) — live stream/provision still NOT DONE"
