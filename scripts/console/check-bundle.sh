#!/usr/bin/env bash
# Proves tofu/console/bundle/ is a fresh build of ui/ at this commit: builds
# ui/ in a temporary copy (pnpm install --frozen-lockfile, pnpm build,
# pnpm build:worker) and compares every file. With --write it replaces the
# bundle with that build instead. The gateway never runs pnpm; the bundle
# comes in by pull request like any other change.
#   scripts/console/check-bundle.sh [--write] [bundle-dir]
set -euo pipefail

write=0
if [ "${1:-}" = "--write" ]; then write=1; shift; fi
bundle="${1:-tofu/console/bundle}"
root="$(git rev-parse --show-toplevel)"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
# Build from tracked Platform inputs only. Never include untracked overrides.
git -C "$root" ls-files -z ui extensions/connector/src/signed-inventory.ts | (cd "$root" && xargs -0 cp --parents -t "$work")
(
  [[ -f "$work/ui/worker/installation.ts" && -f "$work/extensions/connector/src/signed-inventory.ts" ]] || {
    echo 'Incomplete Platform build inputs' >&2; exit 1
  }
  cd "$work/ui"
  pnpm install --frozen-lockfile --silent
  pnpm build >/dev/null
  pnpm build:worker >/dev/null
)

# The bundle: dist/ and the Worker script with its map. wrangler's
# dist-worker/README.md holds a build time, so it is left out.
mkdir -p "$work/out/dist-worker"
cp -R "$work/ui/dist" "$work/out/dist"
cp "$work/ui/dist-worker/index.js" "$work/ui/dist-worker/index.js.map" "$work/out/dist-worker/"
if find "$work/out" ! -type f ! -type d | grep -q .; then
  echo "the build holds a link or a special file" >&2; exit 1
fi

if [ "$write" = 1 ]; then
  rm -rf "$bundle/dist" "$bundle/dist-worker"
  cp -R "$work/out/dist" "$work/out/dist-worker" "$bundle/"
  echo "wrote $bundle from ui/"
else
  # Generated files and source maps can contain private data, even in a one-line diff.
  diff -r --exclude=SOURCE "$work/out" "$bundle" >/dev/null 2>&1 || {
    status=$?
    if [ "$status" -eq 1 ]; then
      echo "Console bundle differs from ui/. Run scripts/console/check-bundle.sh --write" >&2
    else
      echo "Console bundle comparison failed. Check the bundle directory and permissions." >&2
    fi
    exit "$status"
  }
  echo "OK: $bundle is a build of ui/"
fi
