#!/usr/bin/env bash
# Offline smoke test for export-live / diff-policy (no Tailscale API).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
tmp="$(mktemp -d)"
# shellcheck disable=SC2064
trap 'rm -rf "$tmp"' EXIT

mkdir -p "$tmp/export"
cat >"$tmp/export/policy.live.hujson" <<'EOF'
{
  // live
  "grants": [{ "src": ["tag:a"], "dst": ["tag:b"], "ip": ["tcp:22"], }],
}
EOF
cat >"$tmp/repo.hujson" <<'EOF'
{
  // repo
  "grants": [{ "src": ["tag:a"], "dst": ["tag:b"], "ip": ["tcp:22"] }],
}
EOF
echo '{"devices":[{"name":"n1","tags":["tag:a"],"addresses":["100.64.0.1"]}]}' \
  >"$tmp/export/devices.live.json"

# Build TSV the same way export-live does (unit without API).
python3 - "$tmp/export/devices.live.json" "$tmp/export/devices.live.tsv" <<'PY'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
with open(sys.argv[2], "w", encoding="utf-8") as out:
    out.write("# name\ttags\taddresses\n")
    for d in data["devices"]:
        out.write(f"{d['name']}\t{','.join(d['tags'])}\t{' '.join(d['addresses'])}\n")
PY

"$HERE/diff-policy" --export "$tmp/export" --repo "$tmp/repo.hujson"
echo "test-export-diff: match case OK"

cat >"$tmp/repo2.hujson" <<'EOF'
{ "grants": [{ "src": ["tag:a"], "dst": ["tag:b"], "ip": ["tcp:2222"] }] }
EOF
if "$HERE/diff-policy" --export "$tmp/export" --repo "$tmp/repo2.hujson"; then
  echo "test-export-diff: expected mismatch" >&2
  exit 1
fi
echo "test-export-diff: mismatch case OK"

if "$HERE/diff-policy" --export "$tmp/export" --repo "$ROOT/tofu/tailscale/policy.hujson"; then
  echo "test-export-diff: unexpected success without stack" >&2
  exit 1
else
  ec=$?
  [[ "$ec" -eq 2 ]] || { echo "test-export-diff: want exit 2 when repo missing, got $ec" >&2; exit 1; }
fi
echo "test-export-diff: missing-repo case OK"
echo "test-export-diff: ALL PASS"
