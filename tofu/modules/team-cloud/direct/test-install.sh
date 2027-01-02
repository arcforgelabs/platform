#!/bin/bash
# Disposable mount + network namespaces only. No host service changes.
set -euo pipefail
cd "$(dirname "$0")"
if [[ ${1:-} != inside ]]; then
  extra=()
  if [[ -n ${SSH_PACKAGE:-} ]]; then
    extra=(--ro-bind "$SSH_PACKAGE/usr/sbin/sshd" /run/sshd-bin/sshd
           --ro-bind "$SSH_PACKAGE/usr/lib/openssh" /usr/lib/openssh)
  fi
  accounts=$(mktemp)
  trap 'rm -f "$accounts"' EXIT
  cat /etc/passwd > "$accounts"
  echo "sshd:x:987:987::/run/sshd:/usr/sbin/nologin" >> "$accounts"
  echo "arcforge:x:988:988::/home/arcforge:/bin/bash" >> "$accounts"
  bwrap --unshare-all --die-with-parent --ro-bind / / --ro-bind "$accounts" /etc/passwd --dev /dev --proc /proc \
    --tmpfs /etc/ssh --tmpfs /run --tmpfs /tmp --hostname prod-gw-b00001-01 \
    "${extra[@]}" --setenv DIRECT_TEST yes bash "$PWD/test-install.sh" inside
  exit 0
fi
[[ $DIRECT_TEST == yes && $(findmnt -n -o FSTYPE /etc/ssh) == tmpfs ]]
mkdir -p /run/sshd /etc/ssh/sshd_config.d /run/bin
export PATH=/run/bin:/run/sshd-bin:/usr/sbin:/usr/bin
printf '#!/bin/sh\nif test -e /run/fail && test "$1" = reload-or-restart; then exit 1; fi\nif test -e /run/down && test "$3" = cloudflared.service; then exit 1; fi\nexit 0\n' >/run/bin/systemctl
printf '#!/bin/sh\nif test "$2" = route; then echo "default via 192.0.2.254 dev eth0"; else echo "2: eth0 inet 192.0.2.1/24 scope global"; fi\n' >/run/bin/ip
chmod 755 /run/bin/systemctl /run/bin/ip
ssh-keygen -q -t ed25519 -N '' -f /etc/ssh/ssh_host_ed25519_key
ssh-keygen -q -t ed25519 -N '' -f /run/ca
ca=$(cut -d' ' -f1,2 /run/ca.pub)
printf 'Include /etc/ssh/sshd_config.d/*.conf\nPort 2222\nPasswordAuthentication no\nPermitRootLogin no\n' >/etc/ssh/sshd_config
run_install() {
  bash install.sh "$1" prod-gw-b00001-01 20990101000000 operator "$ca"
}
conf=/etc/ssh/sshd_config.d/19-arcforge-direct.conf
dir=/etc/ssh/arcforge-direct
grant=/etc/ssh/arcforge-principals/arcforge
touch /run/fail
if run_install boot; then exit 1; fi
test ! -e "$conf" && test ! -e "$grant" && test ! -e "$dir" || exit 1
rm /run/fail
run_install boot
run_install boot
touch /run/down
if run_install boot; then exit 1; fi
rm /run/down
cp "$conf" /run/original
rm "$conf"
rm -r "$dir"
cp /etc/ssh/ssh_host_ed25519_key.pub /etc/ssh/arcforge-access-ca.pub
cat >/etc/ssh/sshd_config.d/20-arcforge-access.conf <<'CONFIG'
TrustedUserCAKeys /etc/ssh/arcforge-access-ca.pub
AuthorizedPrincipalsFile /etc/ssh/arcforge-principals/%u
Match User arcforge
  LogLevel VERBOSE
Match all
CONFIG
run_install retrofit
run_install retrofit
cmp /run/original "$conf"
sshd -T -C user=arcforge,addr=127.0.0.1,laddr=127.0.0.1,lport=2222,host=local |
  grep -Fx 'trustedusercakeys /etc/ssh/arcforge-access-ca.pub'
check() { "$dir/check" "$1" operator 20990101000000; }
check operator@arcforge.au | grep -Fx 'restrict,pty,expiry-time="20990101000000Z" arcforge'
if check other@arcforge.au; then exit 1; fi
touch /etc/ssh/arcforge-principals/group-support.json
if check operator@arcforge.au; then exit 1; fi
rm /etc/ssh/arcforge-principals/group-support.json
: > "$grant"
if check operator@arcforge.au || run_install retrofit; then exit 1; fi
echo 'PASS boot, rollback, retrofit, repeat, legacy trust, identity, group and closed grant'
