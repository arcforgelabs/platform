#!/usr/bin/env bash
# Offline smoke test for diff-policy (no Tailscale API, no hostname guard).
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
  "tagOwners": { "tag:a": ["autogroup:owner"], "tag:b": ["autogroup:owner"] },
  "grants": [
    { "src": ["tag:a"], "dst": ["tag:b"], "ip": ["tcp:22"], },
    { "src": ["tag:gateway"], "dst": ["tag:workstation"], "ip": ["tcp:11434", "tcp:11436"], },
  ],
}
EOF
cat >"$tmp/repo.hujson" <<'EOF'
{
  // repo — different comment/order, same meaning
  "grants": [
    { "src": ["tag:gateway"], "dst": ["tag:workstation"], "ip": ["tcp:11436", "tcp:11434"] },
    { "src": ["tag:a"], "dst": ["tag:b"], "ip": ["tcp:22"] }
  ],
  "tagOwners": { "tag:b": ["autogroup:owner"], "tag:a": ["autogroup:owner"] }
}
EOF
printf '%s\n' '# name	tags	addresses' 'node-a	tag:a	100.64.0.1' >"$tmp/export/devices.live.tsv"

"$HERE/diff-policy" --export "$tmp/export" --repo "$tmp/repo.hujson"
echo "test-export-diff: canonical match OK"

cat >"$tmp/repo2.hujson" <<'EOF'
{
  "tagOwners": { "tag:a": ["autogroup:owner"], "tag:b": ["autogroup:owner"] },
  "grants": [{ "src": ["tag:a"], "dst": ["tag:b"], "ip": ["tcp:2222"] }]
}
EOF
if "$HERE/diff-policy" --export "$tmp/export" --repo "$tmp/repo2.hujson"; then
  echo "test-export-diff: expected mismatch" >&2
  exit 1
fi
echo "test-export-diff: mismatch case OK"

# Haven live-only tag should flag even if we force equal policies via --repo live
printf '%s\n' '# name	tags	addresses' 'prod-arc-haven	tag:openclaw-gateway,tag:live-only-haven	100.64.0.9' \
  >"$tmp/export/devices.live.tsv"
# Same policy both sides but Haven device has a tag not in tagOwners
if "$HERE/diff-policy" --export "$tmp/export" --repo "$tmp/export/policy.live.hujson"; then
  echo "test-export-diff: expected Haven tag drift failure" >&2
  exit 1
fi
echo "test-export-diff: Haven tag drift OK"

if "$HERE/diff-policy" --export "$tmp/export" --repo "$ROOT/tofu/tailscale/policy.hujson"; then
  echo "test-export-diff: unexpected success without stack" >&2
  exit 1
else
  ec=$?
  [[ "$ec" -eq 2 ]] || { echo "test-export-diff: want exit 2 when repo missing, got $ec" >&2; exit 1; }
fi
echo "test-export-diff: missing-repo case OK"
echo "test-export-diff: ALL PASS"
