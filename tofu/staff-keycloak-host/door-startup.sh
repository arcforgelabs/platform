#!/bin/bash
# Startup script for prod-staff-keycloak (door.tf, platform#599 step 2).
# Google's guest agent runs it as root at every boot. It installs the door:
# a timer that copies the instance metadata value "door-key" to
# /etc/ssh/door/root once a minute, or removes that file when the value is
# empty or missing. sshd reads the file as a second authorized_keys file.
# Only a Compute API caller can set the value (identity@ with YubiKey, through
# platform-tofu). The key line carries an OpenSSH expiry-time, so the door
# closes by itself. nftables keeps port 22 on the tailnet only.
set -euo pipefail

install -d -m 0755 /etc/ssh/door
cat >/etc/ssh/sshd_config.d/20-door.conf <<'CONF'
# The door (door.tf): one more authorized_keys file, set from instance
# metadata. Key only; root only (10-staff-keycloak.conf).
PasswordAuthentication no
KbdInteractiveAuthentication no
AuthorizedKeysFile .ssh/authorized_keys /etc/ssh/door/%u
CONF

cat >/usr/local/sbin/staff-keycloak-door <<'SYNC'
#!/bin/bash
# Copies metadata "door-key" to /etc/ssh/door/root. Fails closed: any fetch
# error, or a value that is not one expiry-time ed25519 line, removes it.
set -uo pipefail
f=/etc/ssh/door/root
v="$(curl -fsS --max-time 10 -H 'Metadata-Flavor: Google' \
  http://169.254.169.254/computeMetadata/v1/instance/attributes/door-key 2>/dev/null)" || v=""
if [[ "$v" =~ ^expiry-time=\"[0-9]{12}Z\"\ ssh-ed25519\ [A-Za-z0-9+/=]+(\ [^[:cntrl:]]*)?$ ]]; then
  if [ "$(cat "$f" 2>/dev/null)" != "$v" ]; then
    umask 077
    printf '%s\n' "$v" >"$f.new" && mv -f "$f.new" "$f"
    echo "door: key set"
  fi
elif [ -e "$f" ]; then
  rm -f "$f"
  echo "door: key removed"
fi
SYNC
chmod 0700 /usr/local/sbin/staff-keycloak-door

cat >/etc/systemd/system/staff-keycloak-door.service <<'UNIT'
[Unit]
Description=Copy the door key from instance metadata (door.tf)
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/staff-keycloak-door
UNIT

cat >/etc/systemd/system/staff-keycloak-door.timer <<'UNIT'
[Unit]
Description=Check the door key every minute (door.tf)
[Timer]
OnBootSec=30s
OnUnitActiveSec=1min
[Install]
WantedBy=timers.target
UNIT

systemctl daemon-reload
systemctl enable --now staff-keycloak-door.timer
/usr/local/sbin/staff-keycloak-door
sshd -t && systemctl reload ssh
