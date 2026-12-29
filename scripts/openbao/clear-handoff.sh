#!/usr/bin/env bash
# Remove the Claude link hand-off copy and all its versions (# #531). Root on prod-forge-gateway, through
# `sudo platform-openbao handoff-clear <commit>` for a legacy copy only.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools bao jq tailscale
BAO_ADDR="$(bao_any_addr)"
export BAO_ADDR
BAO_TOKEN="$(gateway_login)" || die "gateway sign-in to OpenBao failed"
export BAO_TOKEN
trap 'bao token revoke -self >/dev/null 2>&1 || true' EXIT

bao kv metadata delete -mount=secret handoff/claude-link >/dev/null
path=secret/metadata/handoff/claude-link
status=0
response="$(bao read -format=json "$path" 2>&1)" || status=$?
[ "$status" = 2 ] && [ "$response" = "No value found at $path" ] ||
  die "Claude hand-off cleanup unconfirmed. Check metadata before retrying."
say "removed secret/handoff/claude-link and all its versions"
