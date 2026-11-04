#!/usr/bin/env bash
# Time the approved customer root command for c0test (platform#122, #744).
# Run on prod-forge-gateway, from merged source, with a Deploy record,
# Samuel's go and a queue slot. No direct host access or secret assembly.
#
#   scripts/golden-rebuild/rebuild.sh --no-wipe [--out DIR]
#
# Wipe and SSH telemetry are held: no installed root job owns those actions.
set -euo pipefail
umask 077

wipe=1
out="$HOME/golden-rebuild-results"
while [ $# -gt 0 ]; do
  case "$1" in
    --no-wipe) wipe=0; shift ;;
    --out) [ $# -ge 2 ] || { echo '--out requires a directory' >&2; exit 2; }; out="$2"; shift 2 ;;
    *) sed -n '2,8p' "$0" >&2; exit 2 ;;
  esac
done

# Stop before any wipe, sampler, network request or customer command.
if [ "$wipe" = 1 ]; then
  echo 'wipe rebuild held: no approved installed root wipe/sampler owner; use --no-wipe only for an authorised customer-command timing run' >&2
  exit 2
fi

here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
[ -f "$repo/customers/c0test.yaml" ] || { echo 'missing customers/c0test.yaml' >&2; exit 1; }
mkdir -p "$out"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
log="$out/$stamp.log"
t0="$(date +%s.%N)"
set +e
sudo -n platform-customer-gateway apply c0test main >"$log" 2>&1
rc=$?
set -e
t1="$(date +%s.%N)"

python3 -I - "$stamp" "$rc" "$t0" "$t1" >"$out/$stamp.json" <<'PY'
import json
import sys

stamp, rc, start, end = sys.argv[1:]
elapsed = round(float(end) - float(start), 1)
print(json.dumps({
    "host": "prod-gw-c0test-01", "started_utc": stamp, "wipe": False,
    "playbook_exit": int(rc), "openclaw_version": "not collected",
    "seconds": {"wipe": 0, "playbook": elapsed, "tunnel_after_playbook": None, "total": elapsed},
    "slowest_tasks": [], "host_metrics": {},
    "notes": [
        "playbook timing includes the entire root command; its playbook owns the 302 acceptance check",
        "SSH metrics, version probing and wipe remain held pending an approved installed root owner",
        "operator callback environment is not forwarded through the constrained root command",
    ],
}, indent=2))
PY

echo "result: $out/$stamp.json"
cat "$out/$stamp.json"
exit "$rc"
