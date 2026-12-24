#!/usr/bin/env bash
# GitHub-hosted only. Build a Worker-only staging release without provisioning
# Cloudflare Containers. No deploy capability or account credentials.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]]
root="$GITHUB_WORKSPACE/scripts/clawrouter/staging"
pin=f39c7dc32f0aebfbf9925bcf6d322b76b2a556b9
src="$RUNNER_TEMP/stage-source"
out="$RUNNER_TEMP/clawrouter-staging"
mkdir "$out"
git clone --quiet --depth=1 --branch v0.6.0 --single-branch https://github.com/openclaw/clawrouter.git "$src"
cd "$src"
[[ "$(git rev-parse HEAD)" == "$pin" ]]
git apply --check "$root/haiku-v060.patch"
git apply "$root/haiku-v060.patch"
node "$root/disable-direct-vertex.mjs"
bash "$root/../install-bedrock-au" "$src"
pnpm install --frozen-lockfile
pnpm provider:compile -- --output worker/generated/provider-snapshot.json
# Use the same bundler and canonical Worker source as upstream. Large HTTP is
# disabled and its separate Node runtime and container lifecycle are omitted.
node --input-type=module <<'JS'
import {createRequire} from 'node:module'
const {build}=createRequire(import.meta.resolve('wrangler/package.json'))('esbuild')
await build({entryPoints:['worker/index.ts'],bundle:true,format:'esm',platform:'browser',
  outfile:process.env.RUNNER_TEMP+'/router.mjs',external:['cloudflare:workers']})
JS
grep -Fq 'anthropic/claude-haiku-5.5' "$RUNNER_TEMP/router.mjs"
grep -Fq 'google-vertex/global' "$RUNNER_TEMP/router.mjs"
grep -Fq 'staging_direct_vertex_disabled' "$RUNNER_TEMP/router.mjs"
export AU_SNAPSHOT="$src/worker/generated/provider-snapshot.json"
node "$root/wrap.mjs" "$RUNNER_TEMP/router.mjs" "$out/index.js"
TEST_WRAPPED="file://$out/index.js" EXPECT_VERSION=0.6.0 node --test "$root/test.mjs" "$root/../bedrock-au.test.mjs"
(cd "$out" && sha256sum index.js | tee SHA256SUMS)
printf '%s\n' "$pin" > "$out/upstream.txt"
printf '%s\n' "$GITHUB_SHA" > "$out/source.txt"
