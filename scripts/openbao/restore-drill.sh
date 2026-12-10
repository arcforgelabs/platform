#!/usr/bin/env bash
# Restore the latest uploaded snapshot on a fresh, isolated transit drill.
# Run through the fixed gateway drill step after the named target, firewall,
# and separate transit credential have been approved and configured.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools bao jq tailscale curl ssh sha256sum
[ "$#" = 0 ] || die "the restore drill only accepts an existing R2 backup"
# Every OpenBao request stays bound to the drill's verified HTTPS endpoint.
unset BAO_TOKEN VAULT_TOKEN
unset BAO_AGENT_ADDR VAULT_AGENT_ADDR BAO_PROXY_ADDR VAULT_PROXY_ADDR
unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY
unset BAO_SKIP_VERIFY VAULT_SKIP_VERIFY BAO_TLS_SERVER_NAME VAULT_TLS_SERVER_NAME
export BAO_DISABLE_REDIRECTS=true
DRILL=prod-forge-openbao-drill
DRILL_KNOWN_HOSTS="$REPO/ansible/inventory/openbao-drill.known_hosts"
R2_ENV=/etc/arcforge/secrets/openbao/r2-reader.env
OPENBAO_SNAPSHOT_BUCKET=arcforge-openbao-snapshots

# Refuse before reading an R2 credential or opening a production snapshot.
[ -s "$DRILL_KNOWN_HOSTS" ] || die "reviewed drill SSH pin missing; no snapshot fetched"
mapfile -t pin_lines <"$DRILL_KNOWN_HOSTS"
[ "${#pin_lines[@]}" = 1 ] || die "expected one reviewed drill SSH pin; no snapshot fetched"
read -r pin_host pin_type pin_key pin_device extra <<<"${pin_lines[0]}"
[[ "$pin_host" == "$DRILL" && "$pin_type" == ssh-ed25519 && -n "$pin_key" && -n "$pin_device" && -z "$extra" ]] ||
  die "the drill SSH pin needs its recorded Tailnet device ID; no snapshot fetched"
BAO_ADDR="$(bao_addr "$DRILL")"
export BAO_ADDR
gateway_peers="$(tailscale status --json)" || die "cannot read the gateway peer map; no snapshot fetched"
jq -e --arg id "$pin_device" --arg dns "${BAO_ADDR#https://}" '
  ($dns | sub(":8200$"; ".")) as $name |
  [.Peer[] | select(.ID == $id and .DNSName == $name and .Tags == ["tag:openbao-drill"])] | length == 1
' <<<"$gateway_peers" >/dev/null || die "the recorded drill device is absent from the gateway peer map; no snapshot fetched"
drill_ssh=(ssh -i /root/.ssh/openbao-deploy -o IdentitiesOnly=yes -o BatchMode=yes
  -o ConnectTimeout=10 -o ServerAliveInterval=5 -o ServerAliveCountMax=2
  -o UserKnownHostsFile="$DRILL_KNOWN_HOSTS" -o GlobalKnownHostsFile=/dev/null -o CheckHostIP=no
  -o ControlMaster=no -o ControlPath=none -o UpdateHostKeys=no
  -o StrictHostKeyChecking=yes "root@$DRILL")
identity="$("${drill_ssh[@]}" tailscale status --json)" || die "cannot verify drill identity; no snapshot fetched"
jq -e --arg host "$DRILL" --arg id "$pin_device" --arg dns "${BAO_ADDR#https://}" '
  .Self.HostName == $host and .Self.ID == $id and .Self.Tags == ["tag:openbao-drill"] and
  .Self.DNSName == ($dns | sub(":8200$"; "."))
' <<<"$identity" >/dev/null || die "unsafe drill identity; no snapshot fetched"
unseal_ipv4="$(jq -er --arg dns "${BAO_ADDR#https://}" '
  ($dns | sub("^prod-forge-openbao-drill"; "prod-forge-openbao-unseal") | sub(":8200$"; ".")) as $unseal_dns |
  [.Peer[] | select(.DNSName == $unseal_dns and .Tags == ["tag:openbao-unseal"]) |
    .TailscaleIPs[] | select(test("^100\\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\\.[0-9]{1,3}\\.[0-9]{1,3}$"))] |
  select(length == 1) | first
' <<<"$identity")" || die "cannot verify the unseal peer; no snapshot fetched"

egress="$("${drill_ssh[@]}" 'id -u openbao && /usr/sbin/nft -jnn list table inet openbao_guard')" ||
  die "cannot verify drill egress guard; no snapshot fetched"
uid="${egress%%$'\n'*}"
[[ "$uid" =~ ^[1-9][0-9]*$ ]] || die "invalid drill service identity; no snapshot fetched"
jq -e --argjson uid "$uid" --arg unseal "$unseal_ipv4" '
  def match($op; $left; $right): {match: {op: $op, left: $left, right: $right}};
  def interface($name): match("=="; {meta: {key: "oifname"}}; $name);
  def returned: {return: null};
  def owner: .family == "inet" and .table == "openbao_guard";
  def chain($name): [.nftables[] | .chain? // empty | select(owner and .name == $name)];
  def rules($name): [.nftables[] | .rule? // empty | select(owner and .chain == $name) | .expr];
  [.nftables[] | .table? // empty] as $table |
  ($table | length) == 1 and
  ($table[0] | .family == "inet" and .name == "openbao_guard" and ((.flags // []) | length == 0)) and
  (chain("drill_egress") | length == 1 and
    (.[0] | .type == "filter" and .hook == "output" and .prio == 0 and .policy == "accept")) and
  (chain("drill_only") | length == 1 and (.[0] | has("hook") | not)) and
  rules("drill_egress") == [[match("=="; {meta: {key: "skuid"}}; $uid), {jump: {target: "drill_only"}}]] and
  rules("drill_only") == [
    [interface("lo"), returned],
    [interface("tailscale0"), match("=="; {ct: {key: "direction"}}; 1), returned],
    [interface("tailscale0"), match("=="; {payload: {protocol: "ip", field: "daddr"}}; $unseal),
      match("=="; {payload: {protocol: "tcp", field: "dport"}}; 8200), returned],
    [{reject: {type: "icmpx", expr: 1}}]
  ]
' <<<"${egress#*$'\n'}" >/dev/null || die "unsafe drill egress guard; no snapshot fetched"

work="$(mktemp -d /run/openbao-drill.XXXXXX)"
started=false
cleanup() {
  local rc=$?
  if [ -n "${BAO_TOKEN:-}" ] && ! bao token revoke -self >/dev/null 2>&1; then
    say "could not revoke a drill login token; reconcile the isolated drill before reuse" >&2
    [ "$rc" != 0 ] || rc=1
  fi
  if "$started" && ! "${drill_ssh[@]}" 'systemctl disable --now openbao.service &&
      test "$(systemctl is-enabled openbao.service)" = disabled &&
      test "$(systemctl is-active openbao.service)" = inactive'; then
    say "could not keep the isolated drill stopped; resolve its custody before leaving the job" >&2
    [ "$rc" != 0 ] || rc=1
  fi
  rm -rf -- "$work"
  if [ "$rc" = 0 ]; then
    say "restore check passed on $DRILL: one voter, gateway sign-in and check marker verified; drill stopped and disabled"
    say "finish the named drill teardown and revoke its own transit token"
  fi
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# The gateway's CLI may have a saved login or a custom token helper. The
# drill uses an empty config and private home for every OpenBao CLI request.
: >"$work/bao.hcl"
bao() {
  HOME="$work" BAO_CONFIG_PATH="$work/bao.hcl" command bao "$@"
}

status_rc=0
status="$(bao status -format=json)" || status_rc=$?
if { [ "$status_rc" != 0 ] && [ "$status_rc" != 2 ]; } ||
   ! jq -e '.type == "transit" and .initialized == false and .sealed == true' <<<"$status" >/dev/null; then
  die "the drill needs a fresh transit instance; no snapshot fetched"
fi

READER="$work/r2-reader.curlrc"

# Newest snapshot key under one day's prefix (one day is at most 24 keys,
# far below ListObjectsV2's 1000-key page; a truncated page stops the drill).
newest_on() {
  local prefix="$OPENBAO_HOST/$1/" xml
  xml="$(curl -q -f -K "$READER" "$R2_ENDPOINT/$OPENBAO_SNAPSHOT_BUCKET?list-type=2&prefix=${prefix//\//%2F}")" ||
    die "cannot list backups for $prefix"
  if grep -q '<IsTruncated>true</IsTruncated>' <<<"$xml"; then die "listing of $prefix is truncated"; fi
  grep -o '<Key>[^<]*</Key>' <<<"$xml" | sed 's/<[^>]*>//g' |
    grep -E "^${prefix}${1//\//}T[0-9]{6}Z[.]snap$" | sort | tail -n 1 || true
}

# Seconds since the UTC stamp in a key such as host/2026/10/14/20261014T101500Z.snap.
snapshot_age() {
  local stamp created now
  stamp="$(basename "$1" .snap)"
  [[ "$stamp" =~ ^[0-9]{8}T[0-9]{6}Z$ ]] || die "cannot read a time from $1"
  created="$(date -u -d "${stamp:0:8} ${stamp:9:2}:${stamp:11:2}:${stamp:13:2}" +%s)" ||
    die "cannot parse the snapshot time"
  now="$(date -u +%s)"
  echo $((now - created))
}

[ -f "$R2_ENV" ] || die "the gateway needs its read-only OpenBao backup credential"
# shellcheck disable=SC1090
. "$R2_ENV" # R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY
R2_ENDPOINT="https://$R2_ACCOUNT_ID.r2.cloudflarestorage.com"
printf 'user = "%s:%s"\naws-sigv4 = "aws:amz:auto:s3"\nsilent\nshow-error\nretry = 3\n' \
  "$R2_ACCESS_KEY_ID" "$R2_SECRET_ACCESS_KEY" >"$READER"
unset R2_ACCESS_KEY_ID R2_SECRET_ACCESS_KEY
latest="$(newest_on "$(date -u +%Y/%m/%d)")"
[ -n "$latest" ] || latest="$(newest_on "$(date -u -d yesterday +%Y/%m/%d)")"
[ -n "$latest" ] || die "no snapshot in R2 under $OPENBAO_HOST/ for today or yesterday (UTC)"
snap_age="$(snapshot_age "$latest")"
[[ "$snap_age" -ge 0 && "$snap_age" -lt 7200 ]] || die "newest snapshot $latest is outside the last two hours"
curl -q -f -K "$READER" -o "$work/raft.snap" "$R2_ENDPOINT/$OPENBAO_SNAPSHOT_BUCKET/$latest"
rm -f -- "$READER"
check_snapshot "$work/raft.snap"
digest="$(sha256sum "$work/raft.snap")"
say "snapshot $latest, SHA-256 ${digest%% *}"

[ "$(bao_state)" = uninitialised ] || die "$DRILL is already initialised; rebuild the isolated target"

# Only the throwaway root token is used. Normal restore verifies the seal.
started=true
"${drill_ssh[@]}" 'test ! -e /etc/openbao/restore-drill.consumed &&
  install -m 0600 /dev/null /etc/openbao/restore-drill.consumed' ||
  die "cannot reserve this one-use drill target"
BAO_TOKEN="$(bao operator init -recovery-shares=1 -recovery-threshold=1 -format=json | jq -er '.root_token | select(type == "string" and length > 0)')"
export BAO_TOKEN
curl() { command curl -q "$@"; }
wait_active || die "$DRILL did not become active after the throwaway init"
BAO_MAX_RETRIES=0 bao operator raft snapshot restore "$work/raft.snap"
unset BAO_TOKEN

# The restore API schedules the work. The throwaway cluster can still answer
# health checks briefly. The restored copy must accept the gateway certificate.
restored_login() {
  local attempt token
  for attempt in $(seq 30); do
    if token="$(BAO_CLIENT_TIMEOUT=3s BAO_MAX_RETRIES=0 gateway_login 2>/dev/null)" && [ -n "$token" ]; then
      printf '%s' "$token"
      return 0
    fi
    sleep 2
  done
  return 1
}
BAO_TOKEN="$(restored_login)" || die "gateway cannot sign in to the restored copy"
export BAO_TOKEN
peer_addr="${BAO_ADDR#https://}"
peer_addr="${peer_addr%:8200}:8201"
bao operator raft list-peers -format=json | jq -e --arg id "$DRILL" --arg address "$peer_addr" '
  .data.config.servers as $servers | ($servers | length) == 1 and
  ($servers[0] | .node_id == $id and .address == $address and .leader == true and .voter == true)
' >/dev/null || die "restored copy is not a one-voter drill cluster"

gate="$(bao kv list -mount=secret -format=json gate/ 2>/dev/null | jq -er '[.[] | select(test("^audit-[0-9]{8}T[0-9]{6}Z$"))] | sort | last // empty')" ||
  die "no existing recovery check marker in the restored copy"
[ "$(bao kv get -mount=secret -field=result "gate/$gate" 2>/dev/null)" = ok ] || die "restore check marker did not read back"
bao token revoke -self >/dev/null
unset BAO_TOKEN
