#!/usr/bin/env bash
# Verify the complete inventory, then reproduce upstream's pinned edge build.
# Run reproduction only in secretless GitHub-hosted CI, never on a Gateway.
# Usage: check-bundle.sh [--integrity-only] [bundle-dir]
set -euo pipefail
integrity_only=false
if [[ "${1:-}" == --integrity-only ]]; then integrity_only=true; shift; fi
bundle="${1:-tofu/clawrouter-router/bundle}"
[[ $# -le 1 ]] || { echo 'too many arguments' >&2; exit 1; }
bundle="$(cd "$bundle" && pwd)"

# RELEASE is data, never shell input. Compare a closed inventory before any build.
python3 - "$bundle" <<'PY'
import hashlib, pathlib, re, sys
root = pathlib.Path(sys.argv[1])
release = root / 'RELEASE'
if not release.is_file() or release.is_symlink():
    raise SystemExit('missing or symlinked RELEASE')
lines = release.read_text().splitlines()
required = {'repo': 'openclaw/clawrouter',
            'commit': '608050e4e4dae5ebc93919e0759ffb4bf0664528',
            'tag': 'v0.5.0', 'node': 'v24.22.1', 'pnpm': '11.28.4'}
for key, value in required.items():
    if [line for line in lines if line.startswith(key + '=')] != [key + '=' + value]:
        raise SystemExit('unexpected or duplicate RELEASE field: ' + key)
expected = {}
for line in lines:
    if not line.startswith('sha256='):
        continue
    match = re.fullmatch(r'sha256=([0-9a-f]{64})  (index[.]js|assets/[A-Za-z0-9_./@+-]+)', line)
    if not match:
        raise SystemExit('invalid checksum line')
    digest, name = match.groups()
    if '..' in pathlib.PurePosixPath(name).parts or name in expected:
        raise SystemExit('unsafe or duplicate inventory path')
    expected[name] = digest
if 'index.js' not in expected or not any(p.startswith('assets/') for p in expected):
    raise SystemExit('incomplete inventory')
actual = set()
for path in root.rglob('*'):
    if path.is_symlink():
        raise SystemExit('symlink in bundle: ' + str(path))
    if path.is_dir():
        if path.relative_to(root).parts[0] != 'assets':
            raise SystemExit('unexpected directory: ' + str(path))
        continue
    if not path.is_file():
        raise SystemExit('non-regular bundle member')
    name = path.relative_to(root).as_posix()
    if name == 'RELEASE':
        continue
    actual.add(name)
    if name not in expected or hashlib.sha256(path.read_bytes()).hexdigest() != expected[name]:
        raise SystemExit('unexpected file or checksum mismatch: ' + name)
if actual != expected.keys():
    raise SystemExit('missing inventory files: ' + ', '.join(sorted(expected.keys() - actual)))
print('OK: complete bundle inventory (' + str(len(actual)) + ' files)')
PY
$integrity_only && exit 0
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]] \
  || { echo 'reproduction requires secretless GitHub-hosted CI; use --integrity-only for local checks' >&2; exit 1; }
[[ "$(node --version)" == v24.22.1 ]] || { echo 'requires Node v24.22.1' >&2; exit 1; }
[[ "$(pnpm --version)" == 11.28.4 ]] || { echo 'requires pnpm 11.28.4' >&2; exit 1; }

work="$(mktemp -d)"
# This directory is owned by this invocation and contains no retained data.
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/home" "$work/tmp"
# Do not inherit provider credentials or persistent Git/npm/Wrangler profiles.
env -i PATH="$PATH" HOME="$work/home" TMPDIR="$work/tmp" CI=true \
  WRANGLER_SEND_METRICS=false DO_NOT_TRACK=1 \
  CLOUDFLARE_ACCOUNT_ID=fdc03af65091401927c0557d895df743 \
  CLAWROUTER_DEPLOY_ENV=production CLAWROUTER_WORKER_NAME=clawrouter-edge \
  CLAWROUTER_ROUTE_HOSTNAME=clawrouter.arcforge.au \
  CLAWROUTER_POLICY_KV_NAMESPACE=clawrouter-policy \
  CLAWROUTER_POLICY_KV_ID=5ffbe7ba418b4ab0b8961091cbb2ea11 \
  CLAWROUTER_CONTENT_BUCKET=clawrouter-content \
  CLAWROUTER_USAGE_QUEUE=clawrouter-usage \
  CLAWROUTER_USAGE_DLQ=clawrouter-usage-dead-letter \
  CLAWROUTER_CONTENT_RETENTION_DEFAULT=false \
  bash --noprofile --norc -eu -o pipefail -c '
    work=$1
    git clone --quiet --filter=blob:none --no-checkout https://github.com/openclaw/clawrouter.git "$work/src"
    cd "$work/src"
    test "$(git rev-parse v0.5.0^{commit})" = 608050e4e4dae5ebc93919e0759ffb4bf0664528
    git -c advice.detachedHead=false checkout --quiet 608050e4e4dae5ebc93919e0759ffb4bf0664528
    pnpm install --frozen-lockfile
    pnpm provider:compile -- --output worker/generated/provider-snapshot.json
    pnpm --dir admin build
    pnpm cf:config
    pnpm exec wrangler deploy --dry-run --outdir "$work/out" --config .wrangler.generated.toml
  ' -- "$work"
cmp "$work/out/index.js" "$bundle/index.js"
diff -r --no-dereference "$work/src/admin/dist" "$bundle/assets"
(cd "$work/src" && env -i PATH="$PATH" HOME="$work/home" TMPDIR="$work/tmp" CI=true \
  WRANGLER_SEND_METRICS=false DO_NOT_TRACK=1 bash scripts/verify-release.sh)
echo 'OK: bundle reproduces openclaw/clawrouter v0.5.0 (608050e4e4dae5ebc93919e0759ffb4bf0664528)'
