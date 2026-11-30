#!/usr/bin/env bash
# Focused package/mount proof, not a Gateway tool or model acceptance test.
set -euo pipefail
role="$(cd "$(dirname "$0")/.." && pwd)"
image="${1:-openclaw-sandbox:bookworm-slim}"
pin="$(sed -n 's/^    autoreview_revision: //p' "$role/tasks/main.yml")"
checksum="$(sed -n 's/^    autoreview_archive_sha256: //p' "$role/tasks/main.yml")"
[[ "$pin" =~ ^[0-9a-f]{40}$ && "$checksum" =~ ^[0-9a-f]{64}$ ]]
stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT
curl --fail --silent --show-error --location --max-time 30 \
  "https://codeload.github.com/openclaw/agent-skills/tar.gz/$pin" -o "$stage/source.tar.gz"
printf '%s  %s\n' "$checksum" "$stage/source.tar.gz" | sha256sum --check
tar -xzf "$stage/source.tar.gz" -C "$stage" --strip-components=2 \
  --no-same-owner --no-same-permissions "agent-skills-$pin/skills/autoreview"
test -z "$(find "$stage/autoreview" ! -type d ! -type f -print -quit)"
chmod -R u=rwX,go=rX "$stage/autoreview"
tree_checksum="$(sed -n 's/^    autoreview_tree_sha256: //p' "$role/tasks/main.yml")"
test "$(python3 -I "$role/files/autoreview-tree.py" "$stage/autoreview" "$(id -u)" "$(id -g)")" = "$tree_checksum"
expected="$(sha256sum "$stage/autoreview/scripts/autoreview" | cut -d ' ' -f1)"
docker run --rm --pull never --network none --cap-drop ALL --security-opt no-new-privileges \
  --mount "type=bind,src=$stage/autoreview,dst=/skill,readonly" "$image" sh -ec '
    git --version
    result=$(/usr/bin/python3 -I /skill/scripts/autoreview --version)
    echo "$result"
    test "$result" = "autoreview source-sha256:$1"
    grep -Eq " /skill ro[, ]" /proc/self/mountinfo
    if touch /skill/write-probe; then
      echo "The helper mount accepted a write" >&2
      exit 1
    fi
  ' sh "$expected"
