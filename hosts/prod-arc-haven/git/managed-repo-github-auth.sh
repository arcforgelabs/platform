#!/usr/bin/env bash
# Give the Gateway's own Git fetches on Haven the agent's managed GitHub sign-in.
#
# Why: a new chat session makes a managed worktree from the project's partial
# clone. When main has moved, OpenClaw fetches the missing objects from the
# promisor remote inside the Gateway process. That process has no GH_TOKEN
# (OpenClaw adds the agent's token only to exec commands), and the global
# helper `gh auth git-credential` finds no default gh login. The fetch then
# stops with "could not read Username for 'https://github.com'" and the
# session fails before any model runs (26 Nov 2026).
#
# Fix: in each managed project repository with a github.com origin, a
# repository-local credential helper points gh at the agent's managed profile
# directory. The directory is found at run time, so a reconnect that renames
# the profile still works, and no profile name or token is written here.
# Repository-local scope keeps other repositories and the Gateway environment
# as they are. No restart is needed.
#
# Usage (as the Gateway user, deploy):
#   managed-repo-github-auth.sh check   # read only (default)
#   managed-repo-github-auth.sh apply   # write the helper, then verify
# Env: OPENCLAW_STATE_DIR (default ~/.openclaw), AGENT_ID (default arc),
#      REPOS (space-separated owner/name, default arcforgelabs/platform).
# Only the named repositories get the agent's sign-in, so other agents'
# projects never authenticate as this agent.
set -euo pipefail

mode=${1:-check}
case "$mode" in check | apply) ;; *)
  echo "usage: $0 [check|apply]" >&2
  exit 2
  ;;
esac

openclaw_home=${OPENCLAW_STATE_DIR:-$HOME/.openclaw}
repos_wanted=${REPOS:-arcforgelabs/platform}
agent_id=${AGENT_ID:-arc}
agent_hash=$(printf %s "$agent_id" | sha256sum | cut -d' ' -f1)
profiles="$openclaw_home/credentials/github/agents/$agent_hash"
key='credential.https://github.com.helper'
helper="!f() { for d in \"$profiles\"/*/; do if [ -f \"\${d}hosts.yml\" ]; then GH_CONFIG_DIR=\"\$d\" exec gh auth git-credential \"\$@\"; fi; done; exit 1; }; f"

profile_count=0
for d in "$profiles"/*/; do
  [ -f "${d}hosts.yml" ] && profile_count=$((profile_count + 1))
done
echo "agent $agent_id: $profile_count managed GitHub profile(s) with hosts.yml"
if [ "$profile_count" -ne 1 ]; then
  echo "stop: need exactly one managed GitHub profile for $agent_id (found $profile_count); reconnect GitHub for the agent" >&2
  exit 1
fi

# Verify with the Gateway service's PATH when systemd knows it, so the check
# fails if gh is only on the operator's login PATH.
gateway_path=$(systemctl --user show openclaw-gateway -p Environment --value 2>/dev/null |
  tr ' ' '\n' | sed -n 's/^PATH=//p' | head -n 1 || true)
gateway_path=${gateway_path:-$PATH}

# The fetch as the Gateway runs it: a clean environment, no prompt.
clean_ls_remote() {
  env -i HOME="$HOME" PATH="$gateway_path" GIT_TERMINAL_PROMPT=0 \
    git -C "$1" ls-remote --exit-code origin HEAD >/dev/null 2>&1
}

repos=0
failed=0
shopt -s nullglob
for gitdir in "$openclaw_home"/projects/*/*/.git; do
  repo=${gitdir%/.git}
  url=$(git -C "$repo" config --get remote.origin.url || true)
  slug=${url#https://github.com/}
  slug=${slug%.git}
  case "$url" in https://github.com/*) ;; *) continue ;; esac
  case " $repos_wanted " in *" $slug "*) ;; *) continue ;; esac
  repos=$((repos + 1))
  current=$(git -C "$repo" config --local --get-all "$key" || true)
  if [ "$current" = "$(printf '\n%s' "$helper")" ]; then state=set; else state=absent; fi
  if [ "$mode" = apply ] && [ "$state" != set ]; then
    # An empty value resets the helpers from global config, then ours is the only one.
    git -C "$repo" config --local --replace-all "$key" ''
    git -C "$repo" config --local --add "$key" "$helper"
    state=written
  fi
  if clean_ls_remote "$repo"; then fetch=ok; else
    fetch=FAIL
    failed=$((failed + 1))
  fi
  echo "$repo origin=$url helper=$state gateway-fetch=$fetch"
done

echo "repositories: $repos, gateway-fetch failures: $failed"
[ "$repos" -gt 0 ] || { echo "stop: no managed project repository for: $repos_wanted" >&2; exit 1; }
[ "$failed" -eq 0 ]
