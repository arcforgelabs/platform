#!/usr/bin/env bash
# Make the OpenBao bootstrap material on prod-forge-gateway, once (platform#25).
#
#   sudo scripts/openbao/gateway-bootstrap.sh
#
# Run it from a checkout of main on the gateway. Each step skips when its
# output exists, so a second run changes nothing. It needs, and never makes:
#   1. /etc/arcforge/secrets/sops/platform.agekey   the gateway's SOPS key,
#      made once by hand (ansible/roles/gateway-runner/README.md). It prints
#      the public key; the private key stays there.
# It makes:
#   2. secrets/openbao/seal-key.sops.yaml            the 32-byte static seal key,
#      made inside a pipe and written only encrypted. Its id goes to the
#      root-only marker /etc/arcforge/secrets/openbao/seal-key-id, and a
#      second key is never made while the marker or an open bootstrap pull
#      request exists
#   3. /etc/arcforge/secrets/openbao/gateway-client.{key,crt}
#      the gateway's OpenBao identity (cert auth); the key never leaves
#   4. secrets/openbao/r2-writer.sops.yaml           from the snapshot key
#      at /etc/arcforge/secrets/openbao/r2-writer.env
#   5. secrets/openbao/audit-writer.sops.yaml        from the audit key
#      at /etc/arcforge/secrets/openbao/audit-writer.env (platform#219).
#      Mint this separate key on the gateway after Samuel types go.
#   6. secrets/openbao/unseal-r2-writer.sops.yaml    from the unseal box's own
#      key at /etc/arcforge/secrets/openbao/unseal-r2-writer.env (platform#675):
#      one key for its snapshots and its audit logs, from its addresses only.
#   7. secrets/openbao/prod-forge-openbao-{2,3}-{r2,audit}-writer.sops.yaml
#      from each extra Raft voter's own keys at
#      /etc/arcforge/secrets/openbao/<host>-{r2,audit}-writer.env (platform#743).
# Each R2 env files hold R2_ACCOUNT_ID, R2_ACCESS_KEY_ID and R2_SECRET_ACCESS_KEY.
# See ansible/roles/openbao/README.md and docs/secrets/register.toml for scope.
# Then it opens one pull request with the SOPS files. Merge it before the
# Ansible apply. The host stack's state passphrase is not made here: it is
# secrets/tofu-state/prod-forge-openbao.sops.yaml, from
# `platform-tofu new-state-key` like every stack (tofu/bootstrap/README.md).
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools age-keygen sops openssl

SEAL_SOPS=secrets/openbao/seal-key.sops.yaml
SEAL_MARKER=/etc/arcforge/secrets/openbao/seal-key-id

# Stop while an earlier run's pull request is still open: its files are not
# on main yet, and running again could make a second seal key.
# Under platform-openbao there is no checkout: the seal marker check below
# still stops a second seal key.
open_branches=""
if git -C "$REPO" rev-parse --git-dir >/dev/null 2>&1; then
  open_branches="$(git -C "$REPO" ls-remote --heads origin 'chore/openbao-bootstrap-*' | awk '{print $2}')"
fi
[ -z "$open_branches" ] || die "a bootstrap branch exists: ${open_branches//$'\n'/ }; merge or close its pull request, delete the branch, then run again"
if gh auth status >/dev/null 2>&1; then
  open_prs="$(gh pr list -R arcforgelabs/platform --state open --search 'head:chore/openbao-bootstrap-' --json number --jq '.[].number')"
  [ -z "$open_prs" ] || die "a bootstrap pull request is open: #${open_prs//$'\n'/ #}; merge or close it first"
fi

# The seal key in git and the marker on this host must agree.
if [ -f "$REPO/$SEAL_SOPS" ] && [ -f "$SEAL_MARKER" ]; then
  in_git="$(sops --decrypt --extract '["seal_key_id_unencrypted"]' "$REPO/$SEAL_SOPS")"
  [ "$in_git" = "$(cat "$SEAL_MARKER")" ] ||
    die "seal key id in git ($in_git) differs from $SEAL_MARKER ($(cat "$SEAL_MARKER")); stop and find out why"
elif [ ! -f "$REPO/$SEAL_SOPS" ] && [ -f "$SEAL_MARKER" ]; then
  die "seal key $(cat "$SEAL_MARKER") was made here but $SEAL_SOPS is not on main; merge its pull request (or, if it was never pushed, remove $SEAL_MARKER on purpose) before running again"
fi

# 1. The gateway's SOPS key: reuse it, never make it (lib.sh).
need_gateway_key
need_recipients
need_tools age-plugin-yubikey # sops needs it to encrypt to age1yubikey1 recipients

changed=()

# 2. The static seal key. It exists only inside this pipe and, encrypted, in
# the SOPS file. A new key id means a rotation, which is a separate change.
if [ ! -f "$REPO/$SEAL_SOPS" ]; then
  id="$(date -u +%Y%m%dT%H%M%SZ)"
  install -d -m 0700 "$(dirname "$SEAL_MARKER")"
  printf 'seal_key_id_unencrypted: "%s"\nseal_key_b64: %s\n' "$id" "$(openssl rand -base64 32)" |
    sops_encrypt_to "$SEAL_SOPS" yaml
  printf '%s\n' "$id" >"$SEAL_MARKER"
  chmod 0600 "$SEAL_MARKER"
  changed+=("$SEAL_SOPS")
  say "made seal key $id (encrypted only; id in $SEAL_MARKER)"
fi

# 3. The gateway's OpenBao client identity.
if [ ! -f "$GATEWAY_CERT" ]; then
  install -d -m 0700 "$(dirname "$GATEWAY_CERT")"
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
    -days 825 -subj /CN=prod-forge-gateway.openbao-client \
    -keyout "$GATEWAY_KEY" -out "$GATEWAY_CERT" 2>/dev/null
  chmod 0600 "$GATEWAY_KEY"
  say "made $GATEWAY_CERT"
fi
say "gateway client certificate: $(openssl x509 -in "$GATEWAY_CERT" -noout -fingerprint -sha256)"

# 4. The R2 writer key for snapshots only.
r2=/etc/arcforge/secrets/openbao/r2-writer.env
if [ ! -f "$REPO/secrets/openbao/r2-writer.sops.yaml" ]; then
  if [ -f "$r2" ]; then
    # shellcheck source=/dev/null
    (. "$r2"
      printf 'r2_account_id: %s\nr2_access_key_id: %s\nr2_secret_access_key: %s\n' \
        "$R2_ACCOUNT_ID" "$R2_ACCESS_KEY_ID" "$R2_SECRET_ACCESS_KEY") |
      sops_encrypt_to secrets/openbao/r2-writer.sops.yaml yaml
    changed+=(secrets/openbao/r2-writer.sops.yaml)
  else
    say "waiting: $r2 is missing (the GitOps 2 bucket stack mints it)"
  fi
fi

# 5. The separate R2 writer key for audit logs only (platform#219).
audit_r2=/etc/arcforge/secrets/openbao/audit-writer.env
if [ ! -f "$REPO/secrets/openbao/audit-writer.sops.yaml" ]; then
  if [ -f "$audit_r2" ]; then
    # shellcheck source=/dev/null
    (. "$audit_r2"
      printf 'r2_account_id: %s\nr2_access_key_id: %s\nr2_secret_access_key: %s\n' \
        "$R2_ACCOUNT_ID" "$R2_ACCESS_KEY_ID" "$R2_SECRET_ACCESS_KEY") |
      sops_encrypt_to secrets/openbao/audit-writer.sops.yaml yaml
    changed+=(secrets/openbao/audit-writer.sops.yaml)
  else
    say "waiting: $audit_r2 is missing; mint openbao-audit-writer on the gateway after Samuel types go (#219)"
  fi
fi

# 6. The transit unseal box's own R2 writer key (platform#675).
unseal_r2=/etc/arcforge/secrets/openbao/unseal-r2-writer.env
if [ ! -f "$REPO/secrets/openbao/unseal-r2-writer.sops.yaml" ]; then
  if [ -f "$unseal_r2" ]; then
    # shellcheck source=/dev/null
    (. "$unseal_r2"
      printf 'r2_account_id: %s\nr2_access_key_id: %s\nr2_secret_access_key: %s\n' \
        "$R2_ACCOUNT_ID" "$R2_ACCESS_KEY_ID" "$R2_SECRET_ACCESS_KEY") |
      sops_encrypt_to secrets/openbao/unseal-r2-writer.sops.yaml yaml
    changed+=(secrets/openbao/unseal-r2-writer.sops.yaml)
  else
    say "waiting: $unseal_r2 is missing; mint openbao-unseal-r2-writer on the gateway after Samuel types go (#675)"
  fi
fi

# 7. Each extra Raft voter's own R2 writer keys (platform#743): one for
#    snapshots and one for audit logs, each from that box's addresses only.
#    The inventory reads secrets/openbao/<host>-{r2,audit}-writer.sops.yaml.
for host in prod-forge-openbao-2 prod-forge-openbao-3 prod-forge-openbao-4 prod-forge-openbao-5; do
  for kind in r2-writer audit-writer; do
    env_file="/etc/arcforge/secrets/openbao/$host-$kind.env"
    out="secrets/openbao/$host-$kind.sops.yaml"
    [ -f "$REPO/$out" ] && continue
    if [ -f "$env_file" ]; then
      # shellcheck source=/dev/null
      (. "$env_file"
        printf 'r2_account_id: %s\nr2_access_key_id: %s\nr2_secret_access_key: %s\n' \
          "$R2_ACCOUNT_ID" "$R2_ACCESS_KEY_ID" "$R2_SECRET_ACCESS_KEY") |
        sops_encrypt_to "$out" yaml
      changed+=("$out")
    else
      say "waiting: $env_file is missing; mint it on the gateway after Samuel types go (#743)"
    fi
  done
done

if [ ${#changed[@]} -gt 0 ]; then
  open_pr "chore/openbao-bootstrap-$(date -u +%Y%m%d%H%M)" \
    "chore: add the OpenBao bootstrap secrets (SOPS)" \
    "Related: #25. Related: #219. Related: #743. Made by scripts/openbao/gateway-bootstrap.sh on prod-forge-gateway. SOPS-encrypted to .sops.yaml; no value in this body." \
    "${changed[@]}"
else
  say "nothing new to commit"
fi
