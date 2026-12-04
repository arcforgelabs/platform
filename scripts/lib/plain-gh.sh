#!/usr/bin/env bash

plain_gh_env() {
  env \
    -u CLICOLOR \
    -u CLICOLOR_FORCE \
    -u COLORTERM \
    -u GH_FORCE_TTY \
    NO_COLOR=1 \
    FORCE_COLOR=0 \
    CLICOLOR=0 \
    CLICOLOR_FORCE=0 \
    "$@"
}

resolve_plain_gh_bin() {
  type -P octopool 2>/dev/null
}

gh_plain() {
  OCTOPOOL_NO_FALLBACK=1 plain_gh_env octopool gh "$@"
}
