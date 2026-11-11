#!/usr/bin/env bash
# Recommended setup layer: the rendered recommended-setup.json must pass the pinned
# OpenClaw's own checks on this box, and a sandbox container (the image the
# Recommended setup builds, network none) must start fast.
set -euo pipefail
here="$TESTBOX_HERE"
out="$TESTBOX_OUT/recommended-setup"
mkdir -p "$out"
pin="$(jq -r .openclaw_pin "$here/context.json")"
npm install --prefix /opt/oc-pin --no-audit --no-fund --ignore-scripts --silent "openclaw@$pin"
oc=(node /opt/oc-pin/node_modules/openclaw/openclaw.mjs)
home="$(mktemp -d)"
mkdir -p "$home/.openclaw"
cp "$here/recommended-setup.json" "$home/.openclaw/openclaw.json"
HOME="$home" "${oc[@]}" config validate >"$out/config-validate.txt" 2>&1
HOME="$home" "${oc[@]}" sandbox explain --json >"$out/sandbox-explain.json"
jq -e '.sandbox.sessionIsSandboxed and .sandbox.workspaceAccess == "rw"' "$out/sandbox-explain.json" >/dev/null

image="openclaw-sandbox:bookworm-slim"
t0="$(date +%s%N)"
docker build -q -t "$image" - <"$here/sandbox.Dockerfile" >/dev/null
build_ms=$(( ($(date +%s%N) - t0) / 1000000 ))
docker run --rm --network none "$image" true  # warm the image once
: >"$out/start-ms.txt"
for _ in $(seq 20); do
  t0="$(date +%s%N)"
  docker run --rm --network none "$image" true
  echo $(( ($(date +%s%N) - t0) / 1000000 )) >>"$out/start-ms.txt"
done
jq -n --argjson build_ms "$build_ms" --slurpfile s <(jq -s . "$out/start-ms.txt") \
  '{image_build_ms: $build_ms, container_start_ms: ($s[0] | sort), runs: ($s[0] | length)}' >"$out/sandbox.json"
