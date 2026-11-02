#!/usr/bin/env bash
# Remove the Claude link hand-off copy and all its versions (platform#221,
# #531). Root on prod-forge-gateway, through
# `sudo platform-openbao handoff-clear <commit>`, after Samuel says "pasted".
# Without it the copy is unreadable 1 hour after it was written
# (delete_version_after in put-arc-keys.sh); this removes the rest.
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

need_root
need_tools bao jq tailscale
BAO_ADDR="$(bao_addr "$OPENBAO_HOST")"
export BAO_ADDR
BAO_TOKEN="$(gateway_login)" || die "gateway sign-in to OpenBao failed"
export BAO_TOKEN
trap 'bao token revoke -self >/dev/null 2>&1 || true' EXIT

bao kv metadata delete -mount=secret handoff/claude-link >/dev/null
if bao kv metadata get -mount=secret handoff/claude-link >/dev/null 2>&1; then
  die "secret/handoff/claude-link is still there"
fi
say "removed secret/handoff/claude-link and all its versions"
