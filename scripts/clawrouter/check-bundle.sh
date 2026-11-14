#!/usr/bin/env bash
# Builds the ClawRouter edge Worker that tofu/clawrouter-router/bundle/RELEASE (until that stack exists: scripts/clawrouter/RELEASE)
# names, and proves the committed bundle is that build. Needs no token
# (openclaw/clawrouter is public). Runs on a GitHub-hosted runner only:
# never on the gateway or a workstation with keys, where pnpm and upstream's
# build scripts would run beside them (arcforge-proof).
#   scripts/clawrouter/check-bundle.sh [bundle-dir] [out-dir]
# With no index.js in the bundle yet, it only builds into out-dir (CI
# uploads that as an artifact for the first commit of the bundle).
set -euo pipefail

bundle="${1:-tofu/clawrouter-router/bundle}"
out="${2:-$(mktemp -d)}"
release="$bundle/RELEASE"
# Before the stack exists, the release pin lives beside this script (a
# tofu/ directory with no stack would count as a stack).
[ -f "$release" ] || release="$(dirname "$0")/RELEASE"
[ -f "$release" ] || { echo "missing $release" >&2; exit 1; }

value() { sed -n "s/^$1=//p" "$release"; }
repo="$(value repo)"
tag="$(value tag)"
commit="$(value commit)"
[[ "$repo" =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ ]] || { echo "bad repo in RELEASE" >&2; exit 1; }
[[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "bad tag in RELEASE" >&2; exit 1; }
[[ "$commit" =~ ^[0-9a-f]{40}$ ]] || { echo "bad commit in RELEASE" >&2; exit 1; }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
git clone --quiet --filter=blob:none --no-checkout "https://github.com/$repo.git" "$work/src"
[ "$(git -C "$work/src" rev-parse "refs/tags/$tag^{commit}")" = "$commit" ] \
  || { echo "$tag of $repo is not $commit" >&2; exit 1; }
git -C "$work/src" -c advice.detachedHead=false checkout --quiet "$commit"

# The checked-in wrangler config with no routes: tofu owns the custom domain
# and every binding. Upstream's build hook makes the provider snapshot and
# admin/dist.
(cd "$work/src" && pnpm install --frozen-lockfile >/dev/null \
  && CLAWROUTER_OMIT_ROUTES=1 pnpm exec wrangler deploy --dry-run --outdir "$work/out" >/dev/null)
[ -f "$work/out/index.js" ] || { echo "the build made no index.js" >&2; ls "$work/out" >&2; exit 1; }
[ -d "$work/src/admin/dist" ] || { echo "the build made no admin/dist" >&2; exit 1; }

mkdir -p "$out"
cp "$work/out/index.js" "$out/index.js"
cp -R "$work/src/admin/dist" "$out/assets"
# Upstream's own Worker config, for review of the bindings, assets and
# compatibility settings that tofu/clawrouter-router writes. Not uploaded.
cp "$work/src/wrangler.toml" "$out/upstream-wrangler.toml"
(cd "$out" && find . -type f ! -name SHA256SUMS | LC_ALL=C sort | xargs sha256sum > SHA256SUMS)
echo "built $repo $tag ($commit) into $out"

if [ ! -f "$bundle/index.js" ] 2>/dev/null; then
  echo "no committed bundle yet: build only"
  exit 0
fi
# Plain files only, and exactly the build's files.
if find "$bundle" -type l | grep -q .; then echo "the bundle holds a link" >&2; exit 1; fi
diff -r -x RELEASE "$out" "$bundle" \
  || { echo "the build of $repo $commit differs from $bundle" >&2; exit 1; }
echo "OK: $bundle is $repo $tag ($commit)"
