#!/bin/bash
# Daily evidence archive on wazuh-1 (platform#185, step 3). Compresses
# yesterday's archives.json and alerts.json, encrypts them with age to every
# recipient in /etc/wazuh-archive/age-recipients.txt, and uploads them to the
# R2 bucket arcforge-wazuh-archive. The bucket's lock rule keeps each file
# for 365 days (tofu/bootstrap). Nothing plain leaves the host.
#
# Credentials: /etc/wazuh-archive/r2.env (root 0600), written by the
# wazuh-manager role from secrets/wazuh/r2-archive.sops.yaml:
#   AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY (an R2 token for this bucket
#   only, object read and write), R2_ENDPOINT.
# Exit 0 with a note if the file is missing, so the timer does not page
# before the key is placed; the Grafana rule on the heartbeat does.
set -euo pipefail
umask 077

env_file=/etc/wazuh-archive/r2.env
if [ ! -s "$env_file" ]; then
  echo "no $env_file yet: nothing uploaded" >&2
  exit 0
fi
set -a; . "$env_file"; set +a

stamp="${1:-$(date -u -d yesterday +%Y-%m-%d)}"   # or a day to redo
day="$(LC_ALL=C date -u -d "$stamp" +%Y/%b/%d)"     # Wazuh layout: 2026/Oct/25
src=/var/ossec/logs
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

found=0
for kind in archives alerts; do
  base="$src/$kind/$day"
  # Wazuh rotates to ossec-<kind>-<dd>.json.gz at midnight.
  for f in "$base"/ossec-"$kind"-*.json.gz "$base"/ossec-"$kind"-*.json; do
    [ -f "$f" ] || continue
    found=1
    name="wazuh-1/$stamp/$(basename "$f")"
    case "$f" in *.gz) cp "$f" "$work/plain" ;; *) gzip -c "$f" >"$work/plain" ;; esac
    out="$work/$(basename "$f" .gz).gz.age"
    age -R /etc/wazuh-archive/age-recipients.txt -o "$out" "$work/plain"
    shred -u "$work/plain"
    rclone copyto "$out" ":s3:arcforge-wazuh-archive/$name.age" \
      --s3-provider Cloudflare --s3-endpoint "$R2_ENDPOINT" --s3-env-auth \
      --s3-no-check-bucket --immutable --quiet
    echo "uploaded $name.age $(sha256sum "$out" | cut -c1-16)"
  done
done
[ "$found" = 1 ] || { echo "no Wazuh files for $day" >&2; exit 1; }

# Heartbeat for Grafana: Alloy ships the textfile.
tf=/var/lib/arcforge/metrics
if [ -d "$tf" ]; then
  printf 'wazuh_archive_last_success_timestamp %s\n' "$(date +%s)" >"$tf/wazuh_archive.prom.tmp"
  chmod 0644 "$tf/wazuh_archive.prom.tmp"
  mv "$tf/wazuh_archive.prom.tmp" "$tf/wazuh_archive.prom"
fi
