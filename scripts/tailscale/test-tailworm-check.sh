#!/usr/bin/env bash
# Offline tests for tailworm_host_check.py and tailworm_policy_check.py.
# A fake `tailscale` on PATH stands in for tailscaled. No network, no host.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
pass=0
fail=0

check() { # name, want-exit, got-exit, [grep pattern on output file]
  local name="$1" want="$2" got="$3" pat="${4:-}"
  if [[ "$got" != "$want" ]]; then
    echo "FAIL $name: want exit $want, got $got"; fail=$((fail + 1)); return
  fi
  if [[ -n "$pat" ]] && ! grep -qE -- "$pat" "$WORK/out"; then
    echo "FAIL $name: output lacks /$pat/"; fail=$((fail + 1)); return
  fi
  echo "PASS $name"; pass=$((pass + 1))
}

# Fake tailscale CLI. FAKE_RUNSSH, FAKE_PEER_SSH, FAKE_FUNNEL, FAKE_DOWN pick the answers.
mkdir -p "$WORK/bin"
cat >"$WORK/bin/tailscale" <<'SH'
#!/usr/bin/env bash
case "$1 ${2:-}" in
  "version "*) echo "1.104.1"; echo "  go version: test" ;;
  "status --json")
    [[ "${FAKE_DOWN:-0}" == 1 ]] && { echo "failed to connect to local tailscaled" >&2; exit 1; }
    keys='[]'; [[ "${FAKE_PEER_SSH:-0}" == 1 ]] && keys='["ssh-ed25519 AAAAFAKE"]'
    cat <<JSON
{"Self":{"DNSName":"prod-forge-gateway.tail.ts.net.","sshHostKeys":[]},
 "Peer":{"k1":{"DNSName":"prod-forge-openbao.tail.ts.net.","OS":"linux","Tags":["tag:openbao"],"Online":true,"sshHostKeys":$keys},
         "k2":{"DNSName":"prod-monitoring.tail.ts.net.","OS":"linux","Tags":["tag:monitoring"],"Online":true}}}
JSON
    ;;
  "debug prefs")
    if [[ "${FAKE_RUNSSH:-0}" == 1 ]]; then echo '{"RunSSH":true}'; else echo '{"RunSSH":false}'; fi ;;
  "serve status")
    if [[ "${FAKE_FUNNEL:-0}" == 1 ]]; then
      echo '{"TCP":{"443":{"HTTPS":true}},"Web":{"x.ts.net:443":{}},"AllowFunnel":{"x.ts.net:443":true}}'
    else echo '{}'; fi ;;
  "lock status") echo '{"Enabled":false}' ;;
  *) echo "unexpected: $*" >&2; exit 9 ;;
esac
SH
chmod +x "$WORK/bin/tailscale"

host() { PATH="$WORK/bin:$PATH" python3 -I "$HERE/tailworm_host_check.py" >"$WORK/out" 2>&1; }

set +e
host; check "host clean" 0 $? '"run_ssh": false'
FAKE_RUNSSH=1 host; check "host runs Tailscale SSH" 1 $? 'RunSSH true'
FAKE_PEER_SSH=1 host; check "peer runs Tailscale SSH" 1 $? 'peer prod-forge-openbao.tail.ts.net runs Tailscale SSH'
FAKE_PEER_SSH=1 host; check "host key value not printed" 1 $? '"ssh_host_key_count": 1'
if grep -q AAAAFAKE "$WORK/out"; then echo "FAIL host key leaked"; fail=$((fail + 1)); else echo "PASS host key not in output"; pass=$((pass + 1)); fi
FAKE_FUNNEL=1 host; check "funnel on" 1 $? 'Funnel is on'
host; check "tailnet lock read" 0 $? '"tailnet_lock": false'
host; check "host named by tailnet name" 0 $? '"host": "prod-forge-gateway.tail.ts.net"'
FAKE_DOWN=1 host; check "tailscaled down" 2 $? 'tailscale status failed'
PATH="/usr/bin:/bin" python3 -I "$HERE/tailworm_host_check.py" >"$WORK/out" 2>&1
check "no tailscale CLI" 2 $? 'tailscale CLI not found'
set -e

pol() { python3 -I "$HERE/tailworm_policy_check.py" --policy "$1" >"$WORK/out" 2>&1; }
printf '{"grants":[],"ssh":[]}\n' >"$WORK/clean.json"
cat >"$WORK/ssh.hujson" <<'J'
{
  // repo-style HuJSON with a trailing comma
  "ssh": [
    {"action": "accept", "src": ["tag:gateway"], "dst": ["tag:openbao"], "users": ["root"],},
  ],
  "nodeAttrs": [
    {"target": ["tag:web"], "attr": ["funnel"]},
    {"target": ["tag:connector"], "app": {"tailscale.com/app-connectors": [{"name": "x"}]}},
  ],
}
J
printf '[1,2]\n' >"$WORK/array.json"
printf '{"ssh": [1]}\n' >"$WORK/badrule.json"

set +e
pol "$WORK/clean.json"; check "policy clean" 0 $?
pol "$WORK/ssh.hujson"; check "policy ssh rule" 1 $? 'ssh\[0\] accept from tag:gateway to tag:openbao as root'
pol "$WORK/ssh.hujson"; check "policy funnel" 1 $? 'turns on Funnel for tag:web'
pol "$WORK/ssh.hujson"; check "policy app connector" 1 $? 'sets app connectors for tag:connector'
pol "$WORK/missing.json"; check "policy missing file" 2 $?
pol "$WORK/array.json"; check "policy not an object" 3 $?
pol "$WORK/badrule.json"; check "policy bad ssh rule" 3 $?
set -e

echo "tailworm checks: $pass pass, $fail fail"
[[ "$fail" == 0 ]]
