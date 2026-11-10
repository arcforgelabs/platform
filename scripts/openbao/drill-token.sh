# shellcheck shell=bash
# Fixed operations called by staff-setup.sh after the existing share ceremony.
# No production token, policy write, caller path or target override.
drill_token_preflight() {
  need_root
  need_tools sops ssh tailscale
  drill_file=secrets/openbao/drill-transit-token.sops.yaml
  drill_accessor=''
  drill_created=false
  drill_committed=false
  BAO_ADDR="$(bao_addr prod-forge-openbao-unseal)"
  local identity
  identity="$(ssh -i /root/.ssh/openbao-deploy -o IdentitiesOnly=yes -o BatchMode=yes \
    -o StrictHostKeyChecking=yes root@prod-forge-openbao-unseal tailscale status --json)" ||
    die "cannot verify the unseal host; nothing done"
  jq -e --arg addr "$BAO_ADDR" '
    .Self.HostName == "prod-forge-openbao-unseal" and
    .Self.Tags == ["tag:openbao-unseal"] and
    .Self.DNSName == (($addr | sub("^https://"; "") | sub(":8200$"; "")) + ".")' \
    <<<"$identity" >/dev/null || die "unexpected unseal host identity; nothing done"
  [ -n "${PLATFORM_OPENBAO_OUT:-}" ] || die "run the fixed platform-openbao step; nothing done"
  if [ "$mode" = mint ]; then
    [ ! -e "$REPO/$drill_file" ] || die "drill token file exists; reconcile its custody before minting"
    need_recipients
    printf 'test: x\n' | sops --encrypt --input-type yaml --output-type yaml \
      --filename-override "$drill_file" /dev/stdin >/dev/null || die "cannot encrypt the drill input; nothing done"
  else
    [ -f "$REPO/$drill_file" ] && [ ! -L "$REPO/$drill_file" ] || die "no fixed drill input; nothing done"
    drill_accessor="$(sops --decrypt --extract '["accessor"]' "$REPO/$drill_file")"
    [[ "$drill_accessor" =~ ^[A-Za-z0-9_-]{8,128}$ ]] || die "invalid drill accessor; nothing done"
  fi
}

drill_token_change() {
  local receipt token accessor accessors
  if [ "$mode" = mint ]; then
    accessors="$(bao list -format=json auth/token/accessors 2>/dev/null)" || die "cannot reconcile existing tokens; no mint attempted"
    jq -e 'type == "array"' <<<"$accessors" >/dev/null || die "unexpected token inventory; no mint attempted"
    while IFS= read -r accessor; do
      receipt="$(bao token lookup -accessor -format=json "$accessor" 2>/dev/null)" ||
        die "token inventory changed; reconcile before minting"
      if jq -e '.data.display_name == "token-openbao-restore-drill"' <<<"$receipt" >/dev/null; then
        die "an existing drill token needs exact revocation; no mint attempted"
      fi
    done < <(jq -r '.[]' <<<"$accessors")
    unset accessors accessor receipt
    receipt="$(bao token create -orphan -no-default-policy -policy=openbao-autounseal \
      -period=24h -display-name=openbao-restore-drill -format=json 2>/dev/null)" || die "drill token creation result is unknown; reconcile server inventory before retry"
    drill_accessor="$(jq -r .auth.accessor <<<"$receipt")"
    token="$(jq -r .auth.client_token <<<"$receipt")"
    drill_created=true
    [[ "$drill_accessor" =~ ^[A-Za-z0-9_-]{8,128}$ ]] || die "new drill accessor is invalid; cleanup required"
    BAO_TOKEN="$token" bao token lookup -format=json 2>/dev/null |
      jq -e --arg accessor "$drill_accessor" '.data | .accessor == $accessor and
        .display_name == "token-openbao-restore-drill" and .orphan == true and
        .period == 86400 and .policies == ["openbao-autounseal"]' >/dev/null || die "new drill token has unexpected authority"
    printf '%s' "$receipt" | jq '{token: .auth.client_token, accessor: .auth.accessor}' |
      sops_encrypt_to "$drill_file" json
    unset receipt token
    drill_token_publish
  else
    receipt="$(bao token lookup -accessor -format=json "$drill_accessor" 2>/dev/null)" ||
      die "cannot identify this drill token; no revocation attempted"
    jq -e '.data | .display_name == "token-openbao-restore-drill" and .orphan == true and
      .period == 86400 and .policies == ["openbao-autounseal"]' <<<"$receipt" >/dev/null ||
      die "accessor does not identify a drill token; no revocation attempted"
    unset receipt
    bao token revoke -accessor "$drill_accessor" >/dev/null 2>&1 || die "exact drill revocation failed"
    if bao token lookup -accessor "$drill_accessor" >/dev/null 2>&1; then die "drill accessor still valid"; fi
    bao token lookup -format=json 2>/dev/null | jq -e '.data.policies == ["root"]' >/dev/null ||
      die "cannot verify the server after revocation; cleanup receipt incomplete"
    say "exact drill accessor revoked; unseal API remains available"
  fi
}

drill_token_failure_cleanup() {
  local rc="$1"
  if [ "$drill_created" = true ] && [ "$drill_committed" = false ] && [ "$rc" != 0 ]; then
    bao token revoke -accessor "$drill_accessor" >/dev/null 2>&1 ||
      say "WARNING: drill token cleanup failed; reconcile the encrypted accessor and server inventory before any restart" >&2
  fi
}

drill_token_publish() {
  [ "$mode" = mint ] || return 0
  open_pr chore/openbao-drill-token "chore: add the isolated drill token (SOPS)" \
    "Related: #778. Fixed drill-token-mint; review credentials and live admission before placement." "$drill_file"
}
