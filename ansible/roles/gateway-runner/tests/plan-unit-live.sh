#!/usr/bin/env bash
# Live check of the plan unit's view of the host. Run as root on a host with
# systemd and the role's tools (prod-forge-gateway), from a copy of the repo:
#
#   ansible/roles/gateway-runner/tests/plan-unit-live.sh
#
# It runs this checkout's platform-tofu (not the installed one) with every
# path pointed at a throwaway folder: a fake stack, a throwaway age key and
# dummy credentials. A probe stands in for platform-tofu-sandbox, so the
# probe runs with exactly the unit properties that a real plan gets. Nothing
# installed is changed, and no real credential is read.
#
# Checks, inside the plan unit:
# - connecting to the D-Bus system socket (and Docker's) fails;
# - /run holds only the bound files: the two credentials, the DNS stub file,
#   and systemd's own /run/systemd/incoming, which the unit cannot open;
# - /etc/arcforge cannot be read; DNS through the stub works.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 2; }
role="$(cd "$(dirname "$0")/.." && pwd -P)"
tools=/opt/platform-tools/bin
fails=0
pass() { echo "PASS: $*"; }
fail() { echo "FAIL: $*"; fails=$((fails + 1)); }

work="$(mktemp -d /usr/local/lib/plan-unit-live.XXXXXX)"
trap 'rm -rf "$work"' EXIT
chmod 0755 "$work"
mkdir -m 0700 "$work"/{secrets,secrets/plan,config,config/tofu-state,sops}
mkdir -m 0755 "$work/libexec"

# This checkout's platform-tofu, with its paths moved into the throwaway folder.
sed -e "s#^SECRETS=.*#SECRETS=$work/secrets#" \
    -e "s#^SOPS_KEY=.*#SOPS_KEY=$work/sops/key#" \
    -e "s#^CONFIG=.*#CONFIG=$work/config#" \
    -e "s#^LIBEXEC=.*#LIBEXEC=$work/libexec#" \
    "$role/files/platform-tofu" >"$work/platform-tofu"
chmod 0755 "$work/platform-tofu"
cp /etc/arcforge/platform/ip-deny "$work/config/ip-deny" 2>/dev/null ||
  echo 'localhost link-local multicast 10.0.0.0/8' >"$work/config/ip-deny"

# A throwaway age key and a state passphrase encrypted to it, with the role's tools.
"$tools/age-keygen" -o "$work/sops/key" 2>/dev/null
recipient="$("$tools/age-keygen" -y "$work/sops/key")"
printf 'passphrase: %s\n' "$(head -c 24 /dev/urandom | base64)" >"$work/plain.yaml"
(cd / && "$tools/sops" encrypt --age "$recipient" --input-type yaml --output-type yaml "$work/plain.yaml") \
  >"$work/config/tofu-state/probe.sops.yaml"
rm -f "$work/plain.yaml"
echo 'AWS_ACCESS_KEY_ID=dummy' >"$work/secrets/plan/probe.env"

cat >"$work/libexec/platform-tofu-sandbox" <<'PROBE'
#!/usr/bin/env bash
cat >/dev/null  # the checkout stream
echo "RUN-LISTING-BEGIN"
find /run -mindepth 1 2>/dev/null | sort  # /run/systemd/incoming is systemd's, closed to the unit
echo "RUN-LISTING-END"
for sock in /run/dbus/system_bus_socket /var/run/dbus/system_bus_socket /run/docker.sock /run/systemd/private; do
  if python3 -I -c 'import socket,sys; s=socket.socket(socket.AF_UNIX); s.connect(sys.argv[1])' "$sock" 2>/dev/null; then
    echo "CONNECTED $sock"
  else
    echo "REFUSED $sock"
  fi
done
ls /etc/arcforge >/dev/null 2>&1 && echo "ARCFORGE-READABLE" || echo "ARCFORGE-HIDDEN"
getent hosts api.github.com >/dev/null && echo "DNS-OK" || echo "DNS-FAILED"
PROBE
chmod 0755 "$work/libexec/platform-tofu-sandbox"

mkdir -p "$work/checkout/tofu/probe"
out="$(cd "$work/checkout" && "$work/platform-tofu" plan tofu/probe 2>&1)" || { echo "$out"; fail "platform-tofu plan did not run"; }

listing="$(sed -n '/RUN-LISTING-BEGIN/,/RUN-LISTING-END/p' <<<"$out" | sed '1d;$d' | sed -E 's#/run/credentials/[^/]+#/run/credentials/UNIT#')"
expected='/run/credentials
/run/credentials/UNIT
/run/credentials/UNIT/provider
/run/credentials/UNIT/state-passphrase
/run/systemd
/run/systemd/incoming
/run/systemd/resolve
/run/systemd/resolve/stub-resolv.conf'
[ "$listing" = "$expected" ] && pass "/run holds only the bound files" || fail "/run holds: ${listing//$'\n'/ }"
for sock in /run/dbus/system_bus_socket /var/run/dbus/system_bus_socket /run/docker.sock /run/systemd/private; do
  grep -qx "REFUSED $sock" <<<"$out" && pass "cannot connect to $sock" || fail "connected to $sock"
done
grep -qx ARCFORGE-HIDDEN <<<"$out" && pass "/etc/arcforge is hidden" || fail "/etc/arcforge is readable"
grep -qx DNS-OK <<<"$out" && pass "DNS through the stub works" || fail "DNS failed"

[ "$fails" -eq 0 ] && echo "ALL PASS" || { echo "$fails FAILED"; exit 1; }
