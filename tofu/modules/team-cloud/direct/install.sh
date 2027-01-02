#!/bin/bash
# Run from an independent root console. No remote transport or credentials.
set -euo pipefail
umask 077
mode=$1 host=$2 expiry=$3 name=$4
shift 4
ca="$*"
[[ $mode == boot || $mode == retrofit ]]
[[ $host =~ ^prod-gw-[bc][0-9a-hjkmnp-tv-z]{5}-[0-9]{2}$ && $(hostname) == "$host" ]]
[[ $name =~ ^[a-z0-9][a-z0-9._+-]{0,63}$ ]]
[[ $expiry =~ ^[0-9]{14}$ && $expiry > $(date -u +%Y%m%d%H%M%S) ]]
[[ $ca =~ ^(ssh-ed25519|ecdsa-sha2-nistp256|ssh-rsa)\ [A-Za-z0-9+/]+={0,2}$ ]]
# Match only cloudflared's local connection to the instance IPv4.
iface=$(ip -4 route show default | awk '$1 == "default" {print $5}')
[[ $iface =~ ^[a-zA-Z0-9_.-]+$ ]]
mapfile -t ips < <(ip -4 -o addr show dev "$iface" scope global | awk '{split($4,a,"/"); print a[1]}')
[[ ${#ips[@]} == 1 ]]
ip=${ips[0]}
cd /etc/ssh
exec 9>/run/arcforge-direct.lock
flock -n 9
grant=arcforge-principals/arcforge
conf=sshd_config.d/19-arcforge-direct.conf
dir=/etc/ssh/arcforge-direct
line="expiry-time=\"${expiry}Z\" $name"
test ! -e arcforge-principals/group-support.json
healthy() {
  systemctl is-active --quiet ssh.service &&
    systemctl is-active --quiet cloudflared.service
}
if [[ $mode == retrofit ]]; then
  test -s arcforge-access-ca.pub
  test -s sshd_config.d/20-arcforge-access.conf
  test "$(cut -d' ' -f2 arcforge-access-ca.pub)" != "${ca#* }"
  test "$(cat "$grant")" = "$line"
else
  test ! -e arcforge-access-ca.pub
  test ! -e sshd_config.d/20-arcforge-access.conf
fi
systemctl is-active --quiet cloudflared.service
sshd -t
stage=$(mktemp -d /etc/ssh/.direct.XXXXXX)
trap 'rm -rf "$stage"' EXIT
printf '%s\n' "$ca" > "$stage/ca.pub"
ssh-keygen -lf "$stage/ca.pub" >/dev/null
cat > "$stage/check" <<'CHECK'
#!/bin/sh
set -eu
base=/etc/ssh/arcforge-principals
test ! -e "$base/group-support.json"
test "$1" = "$2@arcforge.au"
test "$(cat "$base/arcforge")" = "expiry-time=\"${3}Z\" $2"
printf 'restrict,pty,expiry-time="%sZ" arcforge\n' "$3"
CHECK
cat > "$stage/config" <<CONFIG
Match User arcforge LocalAddress ${ip} Address ${ip}
    TrustedUserCAKeys $dir/ca.pub
    AuthorizedPrincipalsFile none
    AuthorizedPrincipalsCommand $dir/check %i $name $expiry
    AuthorizedPrincipalsCommandUser arcforge
    AuthorizedKeysFile none
    AuthenticationMethods publickey
    DisableForwarding yes
Match all
CONFIG
if test -e "$conf"; then
  cmp -s "$conf" "$stage/config"
  cmp -s "$dir/ca.pub" "$stage/ca.pub"
  cmp -s "$dir/check" "$stage/check"
  test "$(cat "$grant")" = "$line"
  healthy
  exit 0
fi
test ! -e "$dir"
tar -cf "$stage/before.tar" sshd_config sshd_config.d
mkdir -m 0755 "$dir"
seeded=no
rollback() {
  rm -f "$conf"
  if [[ $seeded == yes ]]; then rm -f "$grant"; fi
  rm -f "$dir/check" "$dir/ca.pub" "$dir/before.tar"
  rmdir "$dir"
  sshd -t && systemctl reload-or-restart ssh.service
}
trap rollback ERR
trap 'rollback; exit 1' HUP INT TERM
install -m 0600 "$stage/before.tar" "$dir"
install -m 0644 "$stage/ca.pub" "$dir"
install -m 0755 "$stage/check" "$dir"
if [[ $mode == boot ]]; then
  test ! -e "$grant"
  mkdir -p -m 0755 arcforge-principals
  seeded=yes
  printf '%s\n' "$line" > "$grant"
  chmod 0644 "$grant"
fi
install -m 0644 "$stage/config" "$conf"
sshd -t
sshd -T -C user=arcforge,addr=$ip,laddr=$ip,lport=2222,host=local |
  grep -Fx "trustedusercakeys $dir/ca.pub" >/dev/null
systemctl reload-or-restart ssh.service
healthy
