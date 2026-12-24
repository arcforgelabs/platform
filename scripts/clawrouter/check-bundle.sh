#!/usr/bin/env bash
# Builds the ClawRouter edge Worker that tofu/clawrouter-router/bundle/RELEASE
# names, with the patches in tofu/clawrouter-router/patches, and proves the
# committed bundle is that build. Needs no token (openclaw/clawrouter is
# public). Runs on a GitHub-hosted runner only:
# never on the gateway or a workstation with keys, where pnpm and upstream's
# build scripts would run beside them (arcforge-proof).
#   scripts/clawrouter/check-bundle.sh [bundle-dir] [out-dir]
# CI uploads out-dir as the artifact clawrouter-edge-bundle: a new release
# is committed from that artifact, never built by hand.
set -euo pipefail

bundle="${1:-tofu/clawrouter-router/bundle}"
out="${2:-$(mktemp -d)}"
# Only the manually dispatched stage builds with the extra patch. Its output
# is never compared with or written to the production release directory.
stage=false
if [ "$bundle" = --staging ]; then
  [[ "${GITHUB_ACTIONS:-}" == true && "${GITHUB_EVENT_NAME:-}" == workflow_dispatch && "$#" == 1 ]]
  stage=true
  bundle=tofu/clawrouter-router/bundle
  out="${RUNNER_TEMP:?}/stage-build"
fi
release="$bundle/RELEASE"
[ -f "$release" ] || { echo "missing $release" >&2; exit 1; }

value() { sed -n "s/^$1=//p" "$release"; }
repo="$(value repo)"
tag="$(value tag)"
commit="$(value commit)"
[[ "$repo" =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ ]] || { echo "bad repo in RELEASE" >&2; exit 1; }
# tag=main: a reviewed commit of upstream main that no release tags yet.
[[ "$tag" =~ ^(v[0-9]+\.[0-9]+\.[0-9]+|main)$ ]] || { echo "bad tag in RELEASE" >&2; exit 1; }
[[ "$commit" =~ ^[0-9a-f]{40}$ ]] || { echo "bad commit in RELEASE" >&2; exit 1; }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
git clone --quiet --filter=blob:none --no-checkout "https://github.com/$repo.git" "$work/src"
if [ "$tag" = main ]; then
  # Only a commit on upstream main: never a fork, branch or pull request head.
  git -C "$work/src" merge-base --is-ancestor "$commit" refs/remotes/origin/main \
    || { echo "$commit is not on main of $repo" >&2; exit 1; }
else
  [ "$(git -C "$work/src" rev-parse "refs/tags/$tag^{commit}")" = "$commit" ] \
    || { echo "$tag of $repo is not $commit" >&2; exit 1; }
fi
git -C "$work/src" -c advice.detachedHead=false checkout --quiet "$commit"

# Our own reviewed changes to upstream source, in name order: model rows that
# upstream does not have yet, with the supplier's list price (a hard-cap
# policy budget refuses a model with no price). Each patch must apply cleanly.
patches="$(dirname "$bundle")/patches"
if [ -d "$patches" ]; then
  for patch in $(find "$patches" -maxdepth 1 -type f -name '*.patch' | LC_ALL=C sort); do
    git -C "$work/src" apply --check "$(realpath "$patch")" \
      || { echo "$patch does not apply to $repo $commit" >&2; exit 1; }
    git -C "$work/src" apply "$(realpath "$patch")"
    echo "applied $(basename "$patch")"
  done
fi

if "$stage"; then
  extra="$(realpath scripts/clawrouter/staging/0003-haiku-zdr.patch)"
  git -C "$work/src" apply --check "$extra"
  git -C "$work/src" apply "$extra"
fi

# Outside automatic patch discovery. Enabling this requires a reviewed RELEASE
# change, a SQLite object migration and the private service bindings.
case "$(value prepaid_overlay)" in
  "") ;;
  v1)
    [[ "$stage" == false && "${GITHUB_ACTIONS:-}" == true ]]
    extra="$(realpath scripts/clawrouter/prepaid-overlay.patch)"
    git -C "$work/src" apply --check "$extra"
    git -C "$work/src" apply "$extra"
    for name in route dispatch send fence wallet allowance control identity; do
      module="prepaid-$name.mjs"
      test ! -e "$work/src/worker/$module"
      cp "scripts/clawrouter/$module" "$work/src/worker/$module"
    done
    ;;
  *) echo "bad prepaid_overlay in RELEASE" >&2; exit 1 ;;
esac

case "$(value bedrock_au)" in
  "") ;;
  1) bash scripts/clawrouter/install-bedrock-au "$work/src" ;;
  *) echo "bad bedrock_au in RELEASE" >&2; exit 1 ;;
esac

# The upstream default wrapper adds a separate container runtime. Build
# the canonical Worker entry directly, as in staging, plus the console.
[[ "$repo" = openclaw/clawrouter && "$tag" = main && "$commit" = 2572a527bde4b06fff48be66e2844b3de4f90b06 ]]
(
  cd "$work/src"
  pnpm install --frozen-lockfile >/dev/null
  pnpm provider:compile -- --output worker/generated/provider-snapshot.json
  pnpm --dir admin build
  # The new usage ledger folds older detail. Test the patched source before packaging.
  node --test worker/test/usage-tier-*.test.mjs worker/test/grant-usage.test.mjs \
    worker/test/grant-scope.test.mjs worker/test/budget-scope.test.mjs \
    worker/test/budget-lifecycle.test.mjs worker/test/openai-default-tier.test.mjs
  node --input-type=module <<'JS'
import { createRequire } from 'node:module'
const { build } = createRequire(import.meta.resolve('wrangler/package.json'))('esbuild')
await build({
  entryPoints: ['worker/index.ts'], bundle: true, format: 'esm',
  platform: 'browser', external: ['cloudflare:workers'], outfile: '../out/index.js',
})
JS
)
[ -f "$work/out/index.js" ] || { echo "the build made no index.js" >&2; ls "$work/out" >&2; exit 1; }
[ -d "$work/src/admin/dist" ] || { echo "the build made no admin/dist" >&2; exit 1; }

mkdir -p "$out"
if [[ "$(value bedrock_au)" == 1 ]]; then
  AU_SNAPSHOT="$work/src/worker/generated/provider-snapshot.json" node --test scripts/clawrouter/bedrock-au.test.mjs
fi
cp "$work/out/index.js" "$out/index.js"
cp -R "$work/src/admin/dist" "$out/assets"
# Upstream's own Worker config, for review of the bindings, assets and
# compatibility settings that tofu/clawrouter-router writes. Not uploaded.
cp "$work/src/wrangler.toml" "$out/upstream-wrangler.toml"
(cd "$out" && find . -type f ! -name SHA256SUMS | LC_ALL=C sort | xargs sha256sum > SHA256SUMS)
echo "built $repo $tag ($commit) into $out"

if "$stage"; then
  grep -Fq 'anthropic/claude-haiku-5.5' "$out/index.js"
  grep -Fq 'google-vertex/global' "$out/index.js"
  exit 0
fi

[ -f "$bundle/index.js" ] || { echo "no $bundle/index.js: commit the artifact clawrouter-edge-bundle" >&2; exit 1; }
# Plain files only, and exactly the build's files.
if find "$bundle" -type l | grep -q .; then echo "the bundle holds a link" >&2; exit 1; fi
diff -qr -x RELEASE "$out" "$bundle" \
  || { echo "the build of $repo $commit differs from $bundle" >&2; exit 1; }
echo "OK: $bundle is $repo $tag ($commit)"
