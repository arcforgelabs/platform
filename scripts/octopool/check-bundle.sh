#!/usr/bin/env bash
# Rebuild only on a non-credentialed development/CI host, never the gateway.
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
bundle="$root/tofu/octopool/bundle"
value() { sed -n "s/^$1=//p" "$bundle/RELEASE"; }
commit="$(value commit)"
[[ "$commit" =~ ^[0-9a-f]{40}$ ]]
[[ "$(value repo)" = openclaw/octopool ]]
[[ "$(node --version)" = v24.* ]]
echo "$(value sha256)  $bundle/index.js" | sha256sum -c --quiet -
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
# Optional local checkout is read-only input; archive only the pinned Git tree.
if [ "$#" = 1 ]; then
  git -C "$1" archive "$commit" | tar -x -C "$work"
else
  git -C "$work" init -q
  git -C "$work" fetch -q --depth 1 https://github.com/openclaw/octopool.git "$commit"
  git -C "$work" archive FETCH_HEAD | tar -x -C "$work"
fi
(cd "$work" && [[ "$(pnpm --version)" = "$(value pnpm)" ]] && pnpm install --frozen-lockfile --ignore-scripts >/dev/null && pnpm exec wrangler deploy --dry-run --outdir "$work/out" >/dev/null)
cmp "$bundle/index.js" "$work/out/index.js"
cmp "$bundle/LICENSE" "$work/LICENSE"
diff -r --exclude=SHA256SUMS "$root/tofu/octopool/migrations" "$work/migrations"
echo "OK: unchanged upstream Worker, license and migrations at $commit"
