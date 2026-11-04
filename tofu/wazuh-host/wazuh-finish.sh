#!/bin/bash
# The end of wazuh-1's first boot: change every Wazuh default password, then
# the dashboard's tailnet certificate, the package holds and the update
# timers. First boot runs it as /usr/local/sbin/wazuh-finish. On a box where
# it stopped, `platform-wazuh finish <commit>` runs this file again over SSH
# (Deploy #399). Each step is safe to run twice.
set -euo pipefail
umask 077
work=/root/wazuh-install
done_mark=/var/lib/wazuh-finish.passwords-changed
cd "$work"
# The install defaults never stay on disk, also when a step fails.
trap 'shred -u "$work/old-passwords.txt" 2>/dev/null || true' EXIT

# Indexer users and API users. The new set is in wazuh-passwords.txt (root
# 0600) until `platform-wazuh seal` and `shred` (wazuh-manager README, row 7).
if [ ! -e "$done_mark" ]; then
  tar -xOf wazuh-install-files.tar wazuh-install-files/wazuh-passwords.txt >old-passwords.txt
  api_pw="$(awk '/api_username: .wazuh.$/ {getline; print $2; exit}' old-passwords.txt | tr -d "'")"
  if [ -z "$api_pw" ]; then
    echo "wazuh-finish: no wazuh API password in the install files" >&2
    exit 1
  fi
  # The tool asks the API for a token; the manager may have just restarted.
  for _ in $(seq 60); do
    curl -sk -o /dev/null https://127.0.0.1:55000/ && break
    sleep 5
  done
  tool=/usr/share/wazuh-indexer/plugins/opensearch-security/tools/wazuh-passwords-tool.sh
  # -A is needed with -au and -ap: without it the tool prints its help and
  # changes nothing (Deploy #399). The password lines go to stdout only,
  # never to the tool's log. The old API password is on the command line
  # for a moment, on a box where only root runs.
  bash "$tool" -a -A -au wazuh -ap "$api_pw" >wazuh-passwords.txt 2>&1
  unset api_pw
  shred -u old-passwords.txt
  grep -q 'The password for user admin is ' wazuh-passwords.txt
  grep -q 'The password for Wazuh API user wazuh-wui is ' wazuh-passwords.txt
  touch "$done_mark"
fi
echo "wazuh-finish: passwords changed"

# Dashboard TLS: the tailnet certificate, renewed daily.
dash=/etc/wazuh-dashboard/opensearch_dashboards.yml
/usr/local/sbin/wazuh-dashboard-cert
sed -i 's#^server.ssl.certificate: .*#server.ssl.certificate: /etc/wazuh-dashboard/certs/tailnet.pem#' "$dash"
sed -i 's#^server.ssl.key: .*#server.ssl.key: /etc/wazuh-dashboard/certs/tailnet-key.pem#' "$dash"
systemctl restart wazuh-dashboard

# Wazuh moves only by pull request.
apt-mark hold wazuh-manager wazuh-indexer wazuh-dashboard filebeat
# Security updates again, now that Wazuh is held.
systemctl start apt-daily.timer apt-daily-upgrade.timer unattended-upgrades.service
systemctl daemon-reload
systemctl enable --now wazuh-dashboard-cert.timer
echo "wazuh-finish: done"
