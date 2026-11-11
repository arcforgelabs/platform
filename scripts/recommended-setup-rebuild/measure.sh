#!/usr/bin/env bash
# Read-only performance snapshot of one OpenClaw Gateway host (platform#122).
# The same numbers for the fresh control box (prod-gw-c0test-01) and for a legacy
# Gateway, so tuning a legacy host can be compared with a clean build. It
# changes nothing on the host. Run it from prod-forge-gateway:
#
#   scripts/recommended-setup-rebuild/measure.sh <host> [--user arcforge] [--port 2222] [--tunnel] [--runs 5] [--out DIR]
#
# --tunnel: a customer host, reached through its own tunnel at
# <client id>-ssh.arcforge.space (platform#986), with the build service token
# in TUNNEL_SERVICE_TOKEN_ID and TUNNEL_SERVICE_TOKEN_SECRET.
#
# Run it on a host another manager owns only with that owner's yes.
# Writes DIR/<host>-<UTC time>.json.
set -euo pipefail

host="${1:-}"; [ -n "$host" ] && shift || { sed -n '2,15p' "$0" >&2; exit 2; }
user=arcforge; port=2222; runs=5; out="${HOME}/recommended-setup-rebuild-results"; proxy=()
while [ $# -gt 0 ]; do
  case "$1" in
    --user) user="$2"; shift 2 ;;
    --port) port="$2"; shift 2 ;;
    --runs) runs="$2"; shift 2 ;;
    --tunnel) proxy=(-o "ProxyCommand=cloudflared access ssh --hostname %h"); shift ;;
    --out) out="$2"; shift 2 ;;
    *) sed -n '2,15p' "$0" >&2; exit 2 ;;
  esac
done
mkdir -p "$out"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"

# One SSH session. Every line is "key value"; nothing is written on the host.
ssh -p "$port" "${proxy[@]}" -o BatchMode=yes -o StrictHostKeyChecking=accept-new "${user}@${host}" \
  "sudo bash -s -- $runs" >"$out/.$host.raw" <<'REMOTE'
set -u
runs="$1"
oc() { sudo -iu openclaw bash -lc "openclaw $*" 2>/dev/null; }
ms() { local a b; a=$(date +%s%N); "$@" >/dev/null 2>&1; b=$(date +%s%N); echo $(( (b - a) / 1000000 )); }
echo "cpus $(nproc)"
echo "mem_total_bytes $(awk '/^MemTotal/{print $2*1024}' /proc/meminfo)"
echo "mem_used_bytes $(awk '/^MemTotal/{t=$2}/^MemAvailable/{a=$2}END{print (t-a)*1024}' /proc/meminfo)"
echo "swap_used_bytes $(awk '/^SwapTotal/{t=$2}/^SwapFree/{f=$2}END{print (t-f)*1024}' /proc/meminfo)"
echo "load1 $(cut -d' ' -f1 /proc/loadavg)"
echo "disk_used_bytes $(df -PB1 / | awk 'NR==2{print $3}')"
echo "uptime_s $(cut -d. -f1 /proc/uptime)"
echo "openclaw_version $(oc --version | head -1 | tr ' ' '_')"
echo "openclaw_dir_bytes $(du -sb /home/openclaw/.openclaw 2>/dev/null | cut -f1)"
echo "openclaw_config_bytes $(stat -c %s /home/openclaw/.openclaw/openclaw.json 2>/dev/null)"
echo "openclaw_files $(find /home/openclaw/.openclaw -type f 2>/dev/null | wc -l)"
echo "gateway_rss_bytes $(ps -u openclaw -o rss=,args= 2>/dev/null | awk '/openclaw/ && /gateway/{s+=$1*1024}END{print s+0}')"
echo "openclaw_procs $(ps -u openclaw --no-headers 2>/dev/null | wc -l)"
echo "containers $(docker ps -q 2>/dev/null | wc -l)"
for i in $(seq 1 "$runs"); do
  echo "cli_start_ms $(ms sudo -iu openclaw bash -lc 'openclaw --version')"
  echo "status_ms $(ms sudo -iu openclaw bash -lc 'openclaw gateway status --deep')"
done
REMOTE

python3 -I - "$out/.$host.raw" "$host" "$stamp" >"$out/$host-$stamp.json" <<'PY'
import json, statistics, sys
raw, host, stamp = sys.argv[1:4]
one, many = {}, {}
for line in open(raw):
    k, _, v = line.strip().partition(" ")
    if not k or not v:
        continue
    if k in ("cli_start_ms", "status_ms"):
        many.setdefault(k, []).append(int(v))
        continue
    try:
        one[k] = float(v) if "." in v else int(v)
    except ValueError:
        one[k] = v
for k, vals in many.items():
    one[k.replace("_ms", "_median_ms")] = statistics.median(vals)
    one[k.replace("_ms", "_max_ms")] = max(vals)
print(json.dumps({"host": host, "measured_utc": stamp, **one}, indent=2))
PY
rm -f "$out/.$host.raw"
cat "$out/$host-$stamp.json"
