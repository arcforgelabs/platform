#!/usr/bin/env bash
# Install or verify the Arc Forge Codex and Claude Code user services.
# This script never starts or restarts an agent process.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
USER_UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
HELPER_DIR="$HOME/.local/libexec/arc-forge"
MODE="check"
PROFILE="full"

usage() {
  printf 'usage: %s [--check|--install] [--profile full|workspace|codex]\n' "${0##*/}"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --check) MODE="check" ;;
    --install) MODE="install" ;;
    --profile)
      [[ $# -ge 2 ]] || { printf 'error: --profile requires a value\n' >&2; exit 64; }
      PROFILE="$2"
      shift
      ;;
    -h|--help) usage; exit 0 ;;
    *) printf 'error: unknown argument: %s\n' "$1" >&2; exit 64 ;;
  esac
  shift
done

case "$PROFILE" in
  full)
    units=(
      codex-remote-control.service
      claude-remote-control.service
      'claude-remote-control@.service'
      claude-remote-control-projects.target
    )
    enabled_units=(
      codex-remote-control.service
      claude-remote-control.service
      claude-remote-control-projects.target
    )
    ;;
  workspace)
    units=(codex-remote-control.service claude-remote-control.service)
    enabled_units=(codex-remote-control.service claude-remote-control.service)
    ;;
  codex)
    units=(codex-remote-control.service)
    enabled_units=(codex-remote-control.service)
    ;;
  *) printf 'error: unknown profile: %s\n' "$PROFILE" >&2; exit 64 ;;
esac

check_file() {
  local source="$1" target="$2" label="$3"
  if [[ -f "$target" ]] && cmp -s "$source" "$target"; then
    printf 'OK: %s matches tracked source\n' "$label"
  else
    printf 'WARN: %s is missing or differs from tracked source\n' "$label" >&2
    return 1
  fi
}

check_codex() {
  local codex_path="$HOME/.local/bin/codex" resolved
  resolved="$(readlink -f "$codex_path" 2>/dev/null || true)"
  if [[ ! -x "$codex_path" || "$resolved" != "$HOME/.codex/packages/standalone/releases/"*"/bin/codex" ]]; then
    printf 'WARN: service requires standalone Codex at ~/.local/bin/codex\n' >&2
    return 1
  fi
}

verify() {
  local failures=0 unit
  for unit in "${units[@]}"; do
    check_file "$REPO_ROOT/configs/systemd/${unit/@/-template}" "$USER_UNIT_DIR/$unit" "$unit" || failures=1
  done
  if [[ "$PROFILE" == "full" ]]; then
    check_file \
      "$SCRIPT_DIR/claude-remote-control-start-delay" \
      "$HELPER_DIR/claude-remote-control-start-delay" \
      claude-remote-control-start-delay || failures=1
  fi

  check_codex || failures=1
  if [[ "$PROFILE" != "codex" ]]; then
    [[ -x "$HOME/.local/bin/claude" ]] || { printf 'WARN: %s is missing\n' "$HOME/.local/bin/claude" >&2; failures=1; }
  fi

  if [[ "$(loginctl show-user "$USER" -p Linger --value 2>/dev/null || true)" == "yes" ]]; then
    printf 'OK: systemd user linger is enabled\n'
  else
    printf 'WARN: user linger is disabled; run: sudo loginctl enable-linger %q\n' "$USER" >&2
    failures=1
  fi

  return "$failures"
}

if [[ "$MODE" == "check" ]]; then
  verify
  exit
fi

# Fail before writing/enabling units if their fixed executable is missing.
check_codex

if [[ "$PROFILE" == "full" ]]; then
  install -D -m 0755 \
    "$SCRIPT_DIR/claude-remote-control-start-delay" \
    "$HELPER_DIR/claude-remote-control-start-delay"
fi

for unit in "${units[@]}"; do
  install -D -m 0644 "$REPO_ROOT/configs/systemd/${unit/@/-template}" "$USER_UNIT_DIR/$unit"
done

systemctl --user daemon-reload
systemctl --user enable "${enabled_units[@]}"

printf 'Installed and enabled Remote Control profile %s; no agent processes were started or restarted.\n' "$PROFILE"
verify
