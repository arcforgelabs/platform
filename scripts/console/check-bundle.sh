#!/usr/bin/env bash
# Proves tofu/console/bundle/ is exactly the release that RELEASE names:
# downloads the tarball, checks its SHA-256, unpacks it and compares every
# file. Needs no token (arcforgelabs/console is public).
#   scripts/console/check-bundle.sh [bundle-dir]
set -euo pipefail

bundle="${1:-tofu/console/bundle}"
release="$bundle/RELEASE"
[ -f "$release" ] || { echo "missing $release" >&2; exit 1; }

value() { sed -n "s/^$1=//p" "$release"; }
repo="$(value repo)"
tag="$(value tag)"
sum="$(value sha256)"
[[ "$repo" =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ ]] || { echo "bad repo in RELEASE" >&2; exit 1; }
[[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "bad tag in RELEASE" >&2; exit 1; }
[[ "$sum" =~ ^[0-9a-f]{64}$ ]] || { echo "bad sha256 in RELEASE" >&2; exit 1; }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
name="arcforge-console-$tag.tar.gz"
curl -fsSL --proto '=https' -o "$work/$name" \
  "https://github.com/$repo/releases/download/$tag/$name"
echo "$sum  $work/$name" | sha256sum -c --quiet -

# Plain files and folders only, all inside dist/ or dist-worker/.
if tar -tvzf "$work/$name" | cut -c1 | grep -qv '[-d]'; then
  echo "the tarball holds a link or a special file" >&2; exit 1
fi
if tar -tzf "$work/$name" | grep -Ev '^(dist|dist-worker)(/|$)' | grep -q .; then
  echo "the tarball holds a path outside dist/ and dist-worker/" >&2; exit 1
fi

mkdir "$work/out"
tar -xzf "$work/$name" -C "$work/out" --no-same-owner
[ -f "$work/out/dist/index.html" ] && [ -f "$work/out/dist-worker/index.js" ] \
  || { echo "the tarball has no dist/index.html or dist-worker/index.js" >&2; exit 1; }

diff -r --exclude=RELEASE "$work/out" "$bundle"
echo "OK: $bundle is $repo $tag ($sum)"
