#!/usr/bin/env bash
# Release files left open by crashed or abandoned AI agents.
# Exclusive (+l) opens block everyone else until reverted, so any `agent`
# workspace that still has files open but hasn't been used for
# STALE_HOURS (default 12) gets its opens reverted with -k (server-side
# only; nothing on disk is touched). Human (samuel) workspaces are never
# swept. Silent no-op when the server is unreachable (VM off or bare metal).
set -euo pipefail
export P4PORT="${P4PORT:-192.168.122.239:1666}" P4USER=agent
STALE_HOURS="${STALE_HOURS:-12}"
p4 -ztag info >/dev/null 2>&1 || exit 0

now=$(date +%s)
p4 -ztag -F %client% opened -a -u agent 2>/dev/null | sort -u | while read -r c; do
  [[ -n "$c" ]] || continue
  access=$(p4 -ztag -F %Access% clients -e "$c" 2>/dev/null)
  [[ "$access" =~ ^[0-9]+$ ]] || continue
  age_h=$(( (now - access) / 3600 ))
  if (( age_h >= STALE_HOURS )); then
    n=$(p4 -c "$c" revert -k "//$c/..." 2>/dev/null | wc -l)
    echo "$(date -Is) released $n open file(s) in $c (idle ${age_h}h)"
  fi
done
