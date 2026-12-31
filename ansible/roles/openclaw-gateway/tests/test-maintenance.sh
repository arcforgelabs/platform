#!/usr/bin/env bash
# Exercise both adapters against the same verified archive used by the role.
set -euo pipefail
role="$(cd "$(dirname "$0")/.." && pwd)"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/tests" "$work/files"
cp "$role/tests/agent-maintenance.test.mjs" "$work/tests/"
cp -R "$role/files/agent-maintenance" "$work/files/"
public="$work/files/agent-maintenance/public"
mkdir "$public"
source_file="$role/tasks/maintenance-release.yml"
url=$(awk '$1=="url:" {print $2}' "$source_file")
sha=$(awk '$1=="checksum:" {sub(/^sha256:/,"",$2); print $2}' "$source_file")
curl -fsSL --retry 3 "$url" -o "$work/package.tgz"
echo "$sha  $work/package.tgz" | sha256sum -c -
tar -xzf "$work/package.tgz" -C "$public" --strip-components=1
node --test "$work/tests/agent-maintenance.test.mjs"
