#!/usr/bin/env bash
# The Internal test-box suite (platform#804). Crabbox syncs this folder to a
# new box and runs `bash run.sh` as root; scripts/testbox/testbox adds
# plan.json, context.json, recommended-setup.json and sandbox.Dockerfile first.
# Synthetic data only: no customer, no secret, no model key (Kova uses mock auth).
#
# Layers run in order, each with its own time limit, so one box costs one
# or two billed hours. A layer that fails does not stop the next one. The last thing
# printed is one JSON manifest between the two marker lines; the gateway saves it.
set -uo pipefail
cd "$(dirname "$0")"
here="$(pwd)"
out="$here/out"
mkdir -p "$out"
export DEBIAN_FRONTEND=noninteractive TESTBOX_OUT="$out" TESTBOX_HERE="$here"
started="$(date -u +%FT%TZ)"

layer() {  # layer <name> <seconds>: run <name>.sh, record its exit and time
  local name="$1" limit="$2" t0 rc
  t0="$(date +%s)"
  timeout --kill-after=30 "$limit" bash "$here/$name.sh" >"$out/$name.log" 2>&1
  rc=$?
  echo "{\"exit\": $rc, \"seconds\": $(( $(date +%s) - t0 )), \"limit\": $limit}" >"$out/$name.status.json"
  echo "testbox: layer $name exit $rc"
}

layer setup 600
layer machine 600
layer recommended-setup 600
# A 4 CPU Vultr box took 1795 s here (run 20261105T234532Z); 1 and 2 CPU boxes need more.
layer openclaw 3600

python3 "$here/manifest.py" "$here" "$out" "$started" | tee "$out/manifest.txt"
# Every layer's files come back to the gateway as one archive (--download).
tar -czf "$here/results.tgz" -C "$here" out
grep -q '"status": "pass"' "$out/manifest.txt"
