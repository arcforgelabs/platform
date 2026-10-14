#!/usr/bin/env bash
# Make the OpenBao bootstrap material on prod-forge-gateway, once (platform#25).
#
#   sudo scripts/openbao/gateway-bootstrap.sh
#
# Run it from a checkout of main on the gateway. Each step skips when its
# output exists, so a second run changes nothing. It makes:
#   1. /etc/arcforge/secrets/sops/platform.agekey   the gateway's SOPS key
#      (prints the public key for .sops.yaml; the private key stays here)
#   2. /etc/arcforge/secrets/tofu/state-passphrase  OpenTofu state encryption,
#      with a SOPS copy at secrets/tofu/state-passphrase.sops.yaml
#   3. secrets/openbao/seal-key.sops.yaml            the 32-byte static seal key,
#      made inside a pipe and written only encrypted. Its id goes to the
#      root-only marker /etc/arcforge/secrets/openbao/seal-key-id, and a
#      second key is never made while the marker or an open bootstrap pull
#      request exists
#   4. /etc/arcforge/secrets/openbao/gateway-client.{key,crt}
#      the gateway's OpenBao identity (cert auth); the key never leaves
#   5. secrets/openbao/r2-writer.sops.yaml           from the R2 writer token
#      file that GitOps 2 leaves at /etc/arcforge/secrets/openbao/r2-writer.env
# Then it opens one pull request with the SOPS files. Merge it before the
# Ansible apply.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools age-keygen sops openssl git

SEAL_SOPS=secrets/openbao/seal-key.sops.yaml
SEAL_MARKER=/etc/arcforge/secrets/openbao/seal-key-id

# Stop while an earlier run's pull request is still open: its files are not
# on main yet, and running again could make a second seal key.
open_branches="$(git -C "$REPO" ls-remote --heads origin 'chore/openbao-bootstrap-*' | awk '{print $2}')"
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

# 1. The gateway's SOPS key.
if [ ! -f "$SOPS_AGE_KEY_FILE" ]; then
  install -d -m 0700 "$(dirname "$SOPS_AGE_KEY_FILE")"
  age-keygen -o "$SOPS_AGE_KEY_FILE" 2>/dev/null
  chmod 0600 "$SOPS_AGE_KEY_FILE"
  say "made $SOPS_AGE_KEY_FILE"
fi
say "platform recipient (public): $(age-keygen -y "$SOPS_AGE_KEY_FILE")"
need_recipients
need_tools age-plugin-yubikey # sops needs it to encrypt to age1yubikey1 recipients

changed=()

# 2. The OpenTofu state passphrase.
pass=/etc/arcforge/secrets/tofu/state-passphrase
if [ ! -f "$pass" ]; then
  install -d -m 0700 "$(dirname "$pass")"
  openssl rand -base64 48 >"$pass"
  chmod 0600 "$pass"
  say "made $pass"
fi
if [ ! -f "$REPO/secrets/tofu/state-passphrase.sops.yaml" ]; then
  printf 'state_passphrase: %s\n' "$(cat "$pass")" |
    sops_encrypt_to secrets/tofu/state-passphrase.sops.yaml yaml
  changed+=(secrets/tofu/state-passphrase.sops.yaml)
fi

# 3. The static seal key. It exists only inside this pipe and, encrypted, in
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

# 4. The gateway's OpenBao client identity.
if [ ! -f "$GATEWAY_CERT" ]; then
  install -d -m 0700 "$(dirname "$GATEWAY_CERT")"
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
    -days 825 -subj /CN=prod-forge-gateway.openbao-client \
    -keyout "$GATEWAY_KEY" -out "$GATEWAY_CERT" 2>/dev/null
  chmod 0600 "$GATEWAY_KEY"
  say "made $GATEWAY_CERT"
fi
say "gateway client certificate: $(openssl x509 -in "$GATEWAY_CERT" -noout -fingerprint -sha256)"

# 5. The R2 writer token for snapshots and audit logs.
r2=/etc/arcforge/secrets/openbao/r2-writer.env
if [ ! -f "$REPO/secrets/openbao/r2-writer.sops.yaml" ]; then
  if [ -f "$r2" ]; then
    # shellcheck disable=SC1090,SC1091
    (. "$r2"
      printf 'r2_account_id: %s\nr2_access_key_id: %s\nr2_secret_access_key: %s\n' \
        "$R2_ACCOUNT_ID" "$R2_ACCESS_KEY_ID" "$R2_SECRET_ACCESS_KEY") |
      sops_encrypt_to secrets/openbao/r2-writer.sops.yaml yaml
    changed+=(secrets/openbao/r2-writer.sops.yaml)
  else
    say "waiting: $r2 is missing (the GitOps 2 bucket stack mints it)"
  fi
fi

if [ ${#changed[@]} -gt 0 ]; then
  open_pr "chore/openbao-bootstrap-$(date -u +%Y%m%d%H%M)" \
    "chore: add the OpenBao bootstrap secrets (SOPS)" \
    "Refs #25. Made by scripts/openbao/gateway-bootstrap.sh on prod-forge-gateway. SOPS-encrypted to .sops.yaml; no value in this body." \
    "${changed[@]}"
else
  say "nothing new to commit"
fi
