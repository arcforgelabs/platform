#!/usr/bin/env bash
# Proves tofu/clawsweeper-worker/bundle/ is the ClawSweeper Worker that
# RELEASE names: clones the fork, checks that the commit is on its main
# branch, builds dashboard/ with the fork's own lock file and wrangler and
# upstream's dashboard/wrangler.toml, and compares the files. Needs no token
# (arcforgelabs/clawsweeper is public). Runs on a GitHub-hosted runner only:
# never on the gateway, where pnpm would run beside our keys.
#   scripts/clawsweeper/check-bundle.sh [bundle-dir]
set -euo pipefail

bundle="${1:-tofu/clawsweeper-worker/bundle}"
release="$bundle/RELEASE"
[ -f "$release" ] || { echo "missing $release" >&2; exit 1; }

value() { sed -n "s/^$1=//p" "$release"; }
repo="$(value repo)"
commit="$(value commit)"
sum="$(value sha256)"
[[ "$repo" =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ ]] || { echo "bad repo in RELEASE" >&2; exit 1; }
[[ "$commit" =~ ^[0-9a-f]{40}$ ]] || { echo "bad commit in RELEASE" >&2; exit 1; }
[[ "$sum" =~ ^[0-9a-f]{64}$ ]] || { echo "bad sha256 in RELEASE" >&2; exit 1; }

# Plain files only: RELEASE and the built module.
if find "$bundle" -mindepth 1 ! -name RELEASE ! -name entry.js | grep -q .; then
  echo "the bundle holds a file other than RELEASE and entry.js" >&2; exit 1
fi
[ -f "$bundle/entry.js" ] && [ ! -L "$bundle/entry.js" ] || { echo "missing $bundle/entry.js" >&2; exit 1; }
echo "$sum  $bundle/entry.js" | sha256sum -c --quiet -

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
git clone --quiet --filter=blob:none --no-checkout "https://github.com/$repo.git" "$work/src"
git -C "$work/src" merge-base --is-ancestor "$commit" origin/main \
  || { echo "$commit is not on $repo main" >&2; exit 1; }
git -C "$work/src" -c advice.detachedHead=false checkout --quiet "$commit"

(cd "$work/src" && pnpm install --frozen-lockfile --ignore-scripts >/dev/null \
  && pnpm exec wrangler deploy --dry-run --config dashboard/wrangler.toml --outdir "$work/out" >/dev/null)
cmp "$work/out/entry.js" "$bundle/entry.js" \
  || { echo "the build of $repo $commit differs from bundle/entry.js" >&2; exit 1; }
echo "OK: $bundle is $repo $commit"
