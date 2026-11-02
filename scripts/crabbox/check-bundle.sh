#!/usr/bin/env bash
# Proves tofu/crabbox-coordinator/bundle/ is the stock upstream coordinator
# that RELEASE names: clones the tag, checks its commit, builds worker/ with
# upstream's own lock file and wrangler, and compares every file. Needs no
# token (openclaw/crabbox is public). Runs on a GitHub-hosted runner only:
# never on the gateway, where npm would run beside our keys.
#   scripts/crabbox/check-bundle.sh [bundle-dir]
set -euo pipefail

bundle="${1:-tofu/crabbox-coordinator/bundle}"
release="$bundle/RELEASE"
[ -f "$release" ] || { echo "missing $release" >&2; exit 1; }

value() { sed -n "s/^$1=//p" "$release"; }
repo="$(value repo)"
tag="$(value tag)"
commit="$(value commit)"
sum="$(value sha256)"
[[ "$repo" =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ ]] || { echo "bad repo in RELEASE" >&2; exit 1; }
[[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "bad tag in RELEASE" >&2; exit 1; }
[[ "$commit" =~ ^[0-9a-f]{40}$ ]] || { echo "bad commit in RELEASE" >&2; exit 1; }
[[ "$sum" =~ ^[0-9a-f]{64}$ ]] || { echo "bad sha256 in RELEASE" >&2; exit 1; }

# Plain files and folders only.
if find "$bundle" ! -type f ! -type d | grep -q .; then
  echo "the bundle holds a link or a special file" >&2; exit 1
fi
echo "$sum  $bundle/index.js" | sha256sum -c --quiet -

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$tag" \
  "https://github.com/$repo.git" "$work/src"
[ "$(git -C "$work/src" rev-parse HEAD)" = "$commit" ] \
  || { echo "$repo $tag is not commit $commit" >&2; exit 1; }

(cd "$work/src/worker" && npm ci --ignore-scripts --no-audit --no-fund >/dev/null \
  && npx --no-install wrangler deploy --dry-run --outdir "$work/out" >/dev/null)
echo "$sum  $work/out/index.js" | sha256sum -c --quiet - \
  || { echo "the upstream build differs from bundle/index.js" >&2; exit 1; }

mkdir "$work/cmp"
cp "$work/out/index.js" "$work/cmp/"
cp -r "$work/src/worker/public" "$work/cmp/public"
diff -r --exclude=RELEASE "$work/cmp" "$bundle"
echo "OK: $bundle is $repo $tag ($commit)"
