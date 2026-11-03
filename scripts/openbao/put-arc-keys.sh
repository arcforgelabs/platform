#!/usr/bin/env bash
# Write Arc's keys into OpenBao from the stacks that make them (platform#221,
# #508 lane A, #531). Root on prod-forge-gateway, through
# `sudo platform-openbao arc-keys <commit>`:
#
#   secret/arc/a2a             claude_peer_token (tofu/arc-a2a peer_token)
#   secret/arc/crabbox         Crabbox caller values (tofu/crabbox-coordinator),
#                              only once its output caller_access has "haven"
#   secret/handoff/claude-link the Claude side of the A2A link: authorization,
#                              cf_access_client_id, cf_access_client_secret.
#                              Readable by staff-approve only, and gone 1 hour
#                              after it is written (delete_version_after).
#                              scripts/openbao/handoff-paste.sh reads it once.
#
# Arc's OpenBao Agent (policy arc-read) reads secret/arc/* and writes these
# keys into /run/openbao-agent/openclaw.env for the Gateway (inventory
# openbao_agent_env_files): A2A and Crabbox take no SecretRef. Each path carries its
# register id (docs/secrets/register.toml). Values move only through pipes;
# the script prints paths and field names.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools bao jq tailscale platform-tofu
BAO_ADDR="$(bao_addr "$OPENBAO_HOST")"
export BAO_ADDR
BAO_TOKEN="$(gateway_login)" || die "gateway sign-in to OpenBao failed"
export BAO_TOKEN
trap 'bao token revoke -self >/dev/null 2>&1 || true' EXIT

outputs() { platform-tofu output "tofu/$1" || die "cannot read tofu/$1 outputs; apply it first"; }

# put <path> <register id> [metadata flags]: the JSON object on stdin becomes
# the path's new version.
put() {
  local path="$1" id="$2" body
  body="$(cat)"
  jq -e 'type == "object" and length > 0 and all(.[]; type == "string" and length > 0)' >/dev/null <<<"$body" ||
    die "$path: a value is missing in the stack outputs"
  printf '%s' "$body" | bao kv put -mount=secret "$path" - >/dev/null
  bao kv metadata put -mount=secret -custom-metadata="register_id=$id" "${@:3}" "$path" >/dev/null
  say "wrote secret/$path ($(jq -r 'keys | join(", ")' <<<"$body")), register id $id"
}

outputs arc-a2a | jq '{claude_peer_token: .peer_token.value}' | put arc/a2a arc-a2a-peer
outputs arc-a2a | jq '{authorization: ("Bearer " + .peer_token.value),
  cf_access_client_id: .access_client_id.value, cf_access_client_secret: .access_client_secret.value}' |
  put handoff/claude-link arc-a2a-peer -delete-version-after=1h

crabbox="$(outputs crabbox-coordinator)"
if jq -e '.caller_access.value.haven' >/dev/null <<<"$crabbox"; then
  jq '{CRABBOX_COORDINATOR: .url.value, CRABBOX_COORDINATOR_TOKEN: .shared_token.value,
    CRABBOX_ACCESS_CLIENT_ID: .caller_access.value.haven.client_id,
    CRABBOX_ACCESS_CLIENT_SECRET: .caller_access.value.haven.client_secret}' <<<"$crabbox" |
    put arc/crabbox crabbox-coordinator-tokens
else
  say "skipped secret/arc/crabbox: tofu/crabbox-coordinator has no caller_access for haven yet (#558)"
fi
