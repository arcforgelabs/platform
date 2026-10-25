#!/usr/bin/env bash
# Offline tests for R1 stubs (no live Grafana / Tailscale).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
tmp="$(mktemp -d)"
# shellcheck disable=SC2064
trap 'rm -rf "$tmp"' EXIT

pass=0
fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "OK: $*"; pass=$((pass + 1)); }

# Matcher: one match
cat >"$tmp/receipt.json" <<'EOF'
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "abc123",
  "commit": "deadbeef",
  "target": "tofu/tailscale",
  "token_minted_at": "2026-10-25T10:00:00Z",
  "token_expires_at": "2026-10-25T11:00:00Z",
  "operator": "samuel@arcforge.au",
  "signature_present": true
}
EOF
cat >"$tmp/audit-ok.json" <<'EOF'
[
  {"time": "2026-10-25T10:15:00Z", "event": "update policy file", "plan_sha256": "abc123"}
]
EOF
"$HERE/match-receipt-to-audit.py" --receipt "$tmp/receipt.json" --audit "$tmp/audit-ok.json"
ok "one-to-one match"

# Extra DNS in window
cat >"$tmp/audit-extra.json" <<'EOF'
[
  {"time": "2026-10-25T10:15:00Z", "event": "update policy file", "plan_sha256": "abc123"},
  {"time": "2026-10-25T10:20:00Z", "event": "update dns configuration"}
]
EOF
set +e
"$HERE/match-receipt-to-audit.py" --receipt "$tmp/receipt.json" --audit "$tmp/audit-extra.json"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "extra DNS want exit 1 got $ec"
ok "extra DNS in token hour alerts"

# Relay policy fixture: gateway denied
cat >"$tmp/policy.json" <<'EOF'
{
  "tagOwners": {
    "tag:gateway": ["autogroup:owner"],
    "tag:ts-audit-relay": ["autogroup:owner"]
  },
  "hosts": { "prod-arc-ts-audit-relay": "100.64.0.50" },
  "grants": [
    {"src": ["tag:gateway"], "dst": ["tag:workstation"], "ip": ["tcp:22"]}
  ]
}
EOF
"$HERE/test-relay-policy.py" --fixture "$tmp/policy.json"
ok "gateway denied relay SSH/admin"

# Relay policy fail if gateway can SSH to relay
cat >"$tmp/policy-bad.json" <<'EOF'
{
  "tagOwners": { "tag:gateway": ["autogroup:owner"], "tag:ts-audit-relay": ["autogroup:owner"] },
  "grants": [
    {"src": ["tag:gateway"], "dst": ["tag:ts-audit-relay"], "ip": ["tcp:22"]}
  ]
}
EOF
set +e
"$HERE/test-relay-policy.py" --fixture "$tmp/policy-bad.json"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "open SSH want fail got $ec"
ok "detects gateway SSH to relay"

"$HERE/test-relay-policy.py"
ok "skip when no policy (stub)"

echo "test-r1-offline: ALL PASS ($pass cases)"
