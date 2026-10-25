#!/usr/bin/env bash
# Offline tests for hujson_util + diff-policy (no API).
# Exit 0 only if ALL PASS.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
export PYTHONPATH="$HERE"

tmp="$(mktemp -d)"
# shellcheck disable=SC2064
trap 'rm -rf "$tmp"' EXIT

pass=0
fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "OK: $*"; pass=$((pass + 1)); }

# --- HuJSON string-aware parse ---
python3 - <<'PY'
from hujson_util import load_hujson, canonical

# Inline comment
o = load_hujson('{ "a": 1, // comment\n "b": "x//y" }')
assert o["b"] == "x//y", o

# Block comment
o = load_hujson('{ "a": 1, /* block */ "b": 2 }')
assert o == {"a": 1, "b": 2}

# Comma and bracket characters inside strings must not be eaten
o = load_hujson('{ "s": "a,]" , "t": "x" }')
assert o["s"] == "a,]", o

# Trailing comma
o = load_hujson('{ "grants": [ { "src": ["a"], "dst": ["b"], "ip": ["tcp:22"], }, ], }')
assert o["grants"][0]["ip"] == ["tcp:22"]

# Canonical ignores grant order
a = canonical({"grants": [{"src": ["a"], "dst": ["b"], "ip": ["tcp:22"]}, {"src": ["c"], "dst": ["d"], "ip": ["tcp:1"]}]})
b = canonical({"grants": [{"src": ["c"], "dst": ["d"], "ip": ["tcp:1"]}, {"src": ["a"], "dst": ["b"], "ip": ["tcp:22"]}]})
assert a == b

from hujson_util import ports_cover
assert ports_cover("tcp:11434", 11434)
assert ports_cover("tcp:11434-11436", 11435)
assert ports_cover("11434", 11434)
assert not ports_cover("tcp:22", 11434)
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

# Range coverage unit already in hujson_util; drift uses ports_cover for live vs repo presence
python3 - <<'PY'
from hujson_util import ports_cover
assert ports_cover("tcp:11434-11436", 11434) and ports_cover("tcp:11434-11436", 11436)
print("range cover OK")
PY
ok "port ranges"

# Port on unrelated dst must NOT count as covering Haven/workstation model path for repo
# Live has 11434 only to tag:other; repo has none to workstation — if we only looked at
# any grant, we'd false-positive. Haven flags: live should NOT claim model port toward Haven.
mkdir -p "$tmp/scope/export"
cat >"$tmp/scope/export/policy.live.hujson" <<'EOF'
{
  "tagOwners": { "tag:other": ["autogroup:owner"], "tag:openclaw-gateway": ["autogroup:owner"] },
  "grants": [
    { "src": ["tag:gateway"], "dst": ["tag:other"], "ip": ["tcp:11434", "tcp:11436"] }
  ]
}
EOF
cat >"$tmp/scope/repo.hujson" <<'EOF'
{
  "tagOwners": { "tag:other": ["autogroup:owner"], "tag:openclaw-gateway": ["autogroup:owner"] },
  "grants": [
    { "src": ["tag:gateway"], "dst": ["tag:other"], "ip": ["tcp:11434", "tcp:11436"] }
  ]
}
EOF
printf '%s\n' '# name	tags	addresses' 'prod-arc-haven	tag:openclaw-gateway	100.64.0.9' \
  >"$tmp/scope/export/devices.live.tsv"
# Same policies — match. Model ports are on tag:other, not Haven dst — no HAVEN_DRIFT for ports.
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
"$HERE/diff-policy" --export "$tmp/ports/export" --repo "$tmp/ports/repo.hujson"
ec=$?
set -e
[[ "$ec" -eq 1 ]] || fail "model port drift want 1 got $ec"
ok "Haven/workstation model port drift"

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

echo "test-export-diff: ALL PASS ($pass cases)"
