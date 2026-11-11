#!/usr/bin/env bash
# Time one recommended setup rebuild on the warm test host (platform#122): wipe the
# OpenClaw layer, run the openclaw-gateway playbook, and wait for the address
# to answer 302 to Cloudflare Access. Run it on prod-forge-gateway from a copy
# of a merged commit, as the user that runs the openclaw-gateway playbook:
#
#   scripts/recommended-setup-rebuild/rebuild.sh [--no-wipe] [--out DIR]
#
# The test host is client ID c0test, which scripts/customers/client-id never
# hands out (platform#514): host prod-gw-c0test-01, file customers/c0test.yaml.
# Customer hosts are not on the tailnet (platform#986): SSH and the playbook
# go through the host's own tunnel (c0test-ssh.arcforge.space), so the run
# needs the build service token in TUNNEL_SERVICE_TOKEN_ID and
# TUNNEL_SERVICE_TOKEN_SECRET, as platform-customer-gateway sets them.
#
# No Linode is made or deleted, so a rebuild adds no Linode hour. It writes
# DIR/<UTC time>.json (phase times, the ten slowest tasks, peak memory, peak
# load, disk use) and DIR/<UTC time>.log (the playbook output). No secret is
# read or printed here; the playbook reads the customer's secrets file.
set -euo pipefail

customer=c0test
wipe=1
out="${HOME}/recommended-setup-rebuild-results"
while [ $# -gt 0 ]; do
  case "$1" in
    --no-wipe) wipe=0; shift ;;
    --out) out="$2"; shift 2 ;;
    *) sed -n '2,16p' "$0" >&2; exit 2 ;;
  esac
done
host="prod-gw-${customer}-01"
ssh_host="${customer}-ssh.arcforge.space"
[ -n "${TUNNEL_SERVICE_TOKEN_ID:-}" ] && [ -n "${TUNNEL_SERVICE_TOKEN_SECRET:-}" ] || {
  echo "set TUNNEL_SERVICE_TOKEN_ID and TUNNEL_SERVICE_TOKEN_SECRET (build service token, platform#986)" >&2; exit 1; }

here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
[ -f "$repo/customers/${customer}.yaml" ] || { echo "missing customers/${customer}.yaml" >&2; exit 1; }
mkdir -p "$out"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
log="$out/$stamp.log"
samples="$(mktemp)"
ssh_cmd=(ssh -o "ProxyCommand=cloudflared access ssh --hostname %h" -o BatchMode=yes
  -o StrictHostKeyChecking=accept-new "arcforge@${ssh_host}")
now() { date +%s.%N; }
since() { awk -v a="$1" -v b="$(now)" 'BEGIN{printf "%.1f", b-a}'; }

# Host sampler: every 5 s, time, load1, memory used, memory total, disk used.
"${ssh_cmd[@]}" 'while :; do
  printf "%s %s %s %s\n" "$(date +%s)" "$(cut -d" " -f1 /proc/loadavg)" \
    "$(awk "/^MemTotal/{t=\$2}/^MemAvailable/{a=\$2}END{print (t-a)*1024, t*1024}" /proc/meminfo)" \
    "$(df -PB1 / | awk "NR==2{print \$3}")"
  sleep 5; done' >"$samples" 2>/dev/null &
sampler=$!
trap 'kill "$sampler" 2>/dev/null || true; rm -f "$samples"' EXIT

t0="$(now)"
wipe_s=0
if [ "$wipe" = 1 ]; then
  "${ssh_cmd[@]}" "sudo bash -s -- $host" <"$here/wipe-openclaw.sh" >>"$log" 2>&1
  wipe_s="$(since "$t0")"
fi

t1="$(now)"
set +e
( cd "$repo/ansible" &&
  ANSIBLE_CALLBACKS_ENABLED=ansible.posix.profile_tasks PROFILE_TASKS_SORT_ORDER=descending \
  PROFILE_TASKS_TASK_OUTPUT_LIMIT=all \
  ansible-playbook playbooks/openclaw-gateway.yml -e "customer=${customer}" --diff ) >>"$log" 2>&1
rc=$?
set -e
t2="$(now)"
playbook_s="$(since "$t1")"

# The playbook already checks the 302; this times the first answer from
# outside the run, so a slow tunnel shows on its own.
tunnel_s=-1
for _ in $(seq 1 60); do
  loc="$(curl -sS -o /dev/null -m 10 -w '%{http_code} %{redirect_url}' "https://${customer}.arcforge.space/" || true)"
  case "$loc" in 302\ *cloudflareaccess.com*) tunnel_s="$(since "$t2")"; break ;; esac
  sleep 2
done
total_s="$(since "$t0")"
kill "$sampler" 2>/dev/null || true
wait "$sampler" 2>/dev/null || true

version="$("${ssh_cmd[@]}" "sudo -iu openclaw bash -lc 'openclaw --version'" 2>/dev/null || echo unknown)"

python3 -I - "$log" "$samples" "$host" "$stamp" "$wipe" "$rc" "$version" \
  "$wipe_s" "$playbook_s" "$tunnel_s" "$total_s" >"$out/$stamp.json" <<'PY'
import json, re, sys
log, samples, host_name, stamp, wipe, rc, version = sys.argv[1:8]
wipe_s, playbook_s, tunnel_s, total_s = map(float, sys.argv[8:12])
tasks = []
for line in open(log, errors="replace"):
    m = re.match(r"^(.+?) -{3,} (\d+\.\d+)s\s*$", line.rstrip())
    if m:
        tasks.append({"task": m.group(1).strip(), "seconds": float(m.group(2))})
rows = []
for line in open(samples):
    p = line.split()
    if len(p) == 5:
        rows.append([float(x) for x in p])
host = {}
if rows:
    host = {
        "samples": len(rows),
        "peak_load1": max(r[1] for r in rows),
        "peak_mem_used_bytes": int(max(r[2] for r in rows)),
        "mem_total_bytes": int(rows[0][3]),
        "disk_used_start_bytes": int(rows[0][4]),
        "disk_used_end_bytes": int(rows[-1][4]),
    }
print(json.dumps({
    "host": host_name,
    "started_utc": stamp,
    "wipe": wipe == "1",
    "playbook_exit": int(rc),
    "openclaw_version": version.strip(),
    "seconds": {"wipe": wipe_s, "playbook": playbook_s,
                "tunnel_after_playbook": tunnel_s, "total": total_s},
    "slowest_tasks": sorted(tasks, key=lambda t: -t["seconds"])[:10],
    "host_metrics": host,
}, indent=2))
PY

# The same read-only snapshot a legacy Gateway gets, for comparison.
[ "$rc" = 0 ] && "$here/measure.sh" "$ssh_host" --tunnel --out "$out" >/dev/null || true

echo "result: $out/$stamp.json"
cat "$out/$stamp.json"
[ "$rc" = 0 ] && [ "$tunnel_s" != -1 ]
