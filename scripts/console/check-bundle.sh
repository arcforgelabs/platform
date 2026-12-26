#!/usr/bin/env bash
# Proves tofu/console/bundle/ is a fresh build of the selected ui/ source: builds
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
# Temporary production cut for #2588. Revert this pin and restore the
# development bundle together before taking another Console change.
live=5bd54359cc7f91a388ab1ab621cfaca091810731
checkout=ee08e802573a024dddf60c22f8ffed6828a85b71
fix=dcfb9a6cd9179000959a16e587155334900bbbd2
# Development ui/ when this cut was taken. The cut does not include it.
base=5b17d682b60e9cf79eaa705472e0aecacf1952a0
if ! git -C "$root" diff --quiet "$base" -- ui; then
  echo "Restore the development bundle before changing ui/ (#2588)." >&2
  exit 1
fi
git -C "$root" archive "$live" ui | tar -xf - -C "$work"
git -C "$root" diff --no-ext-diff --no-textconv --binary "$checkout^" "$checkout" -- ui |
  (cd "$work" && git apply --whitespace=error -)
git -C "$root" diff --no-ext-diff --no-textconv --binary "$fix^" "$fix" -- ui |
  (cd "$work" && git apply --whitespace=error -)
(
  cd "$work/ui"
  pnpm install --frozen-lockfile --silent
  pnpm exec vitest run --project worker worker/keycloak.test.ts worker/routes/accounts.test.ts \
    worker/routes/staff-people.test.ts worker/routes/team.test.ts worker/checkout.test.ts
  pnpm build >/dev/null
  pnpm build:worker >/dev/null
)
# This cut must not change a single served page.
git -C "$root" archive "$live" tofu/console/bundle/dist | tar -xf - -C "$work"
diff -qr "$work/tofu/console/bundle/dist" "$work/ui/dist"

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
  diff -r --exclude=SOURCE "$work/out" "$bundle" || {
    echo "$bundle is not a build of ui/: run scripts/console/check-bundle.sh --write" >&2; exit 1; }
  echo "OK: $bundle is a build of ui/"
fi
