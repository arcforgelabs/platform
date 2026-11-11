#!/usr/bin/env bash
# OpenClaw layer: upstream's own tests. Kova (the lab that upstream's nightly
# openclaw-performance.yml runs) with mock auth, on the pinned release and on
# the newest release; then upstream's SQLite smoke bench from the pinned tag.
set -uo pipefail
here="$TESTBOX_HERE"
out="$TESTBOX_OUT/openclaw"
mkdir -p "$out/kova"
KOVA_COMMIT=9b52478d12a6aa5b01a73fb611409419cc127b63  # v0.2.2
pin="$(jq -r .openclaw_pin "$here/context.json")"
newest="$(npm view openclaw version 2>/dev/null || echo "$pin")"
echo "{\"pin\": \"$pin\", \"newest\": \"$newest\", \"kova\": \"$KOVA_COMMIT\"}" >"$out/versions.json"
fail=0
# Everything up to the SQLite bench also goes to kova.log, so the manifest
# can show why Kova ran or did not run (the layer log tail is SQLite output).
exec 3>&1 4>&2
exec > >(tee "$out/kova.log") 2>&1

git clone -q https://github.com/openclaw/Kova.git /opt/kova
git -C /opt/kova checkout -q "$KOVA_COMMIT"
(cd /opt/kova && npm ci --no-audit --no-fund --silent) || exit 1
# Our state: the recommended runtime subset on top of a fresh OpenClaw home.
# The kova-* files sit at the suite's top level: Crabbox's directory sync
# brought no file from a subfolder to the box (Linode run 20261105T230527Z).
sed "s|@SETUP@|$here/recommended-setup.json|; s|@APPLY@|$here/kova-arcforge-apply-recommended-setup.mjs|" \
  "$here/kova-arcforge-recommended-setup.json" >/opt/kova/states/arcforge-recommended-setup.json
kova=(node /opt/kova/bin/kova.mjs)

while read -r scenario state repeat; do
  [ -z "$scenario" ] || [ "${scenario#\#}" != "$scenario" ] && continue
  targets=("$pin")
  [ "$newest" = "$pin" ] || targets+=("$newest")
  for target in "${targets[@]}"; do
    n="$repeat"
    [ "$target" = "$pin" ] || n=1  # the newest release gets one pass, for drift
    name="$scenario.$state.$target"
    if "${kova[@]}" run --scenario "$scenario" --state "$state" --target "npm:$target" \
      --auth mock --repeat "$n" --execute --json --report-dir "$out/kova/$name" >"$out/kova/$name.json" 2>"$out/kova/$name.err" </dev/null; then
      echo "PASS kova $name"
    else
      echo "FAIL kova $name"
      tail -n 5 "$out/kova/$name.err"
      fail=1
    fi
  done
done <"$here/kova-cases.txt"
if ! compgen -G "$out/kova/*.json" >/dev/null; then
  echo "FAIL kova: no scenario ran (cases: $(wc -l <"$here/kova-cases.txt" 2>&1))"
  fail=1
fi
exec 1>&3 2>&4 3>&- 4>&-

# Upstream's SQLite state bench, smoke profile, from the pinned tag's source.
git clone -q --depth 1 --branch "v$pin" https://github.com/openclaw/openclaw.git /opt/oc-src
cd /opt/oc-src
corepack enable
if pnpm install --frozen-lockfile --ignore-scripts --silent && pnpm test:sqlite:perf:smoke; then
  cp .artifacts/sqlite-perf/smoke.json "$out/sqlite-smoke.json"
  echo "PASS sqlite smoke"
else
  echo "FAIL sqlite smoke"
  fail=1
fi
exit "$fail"
