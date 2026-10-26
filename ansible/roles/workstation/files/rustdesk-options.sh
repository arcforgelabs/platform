#!/usr/bin/env bash
# Set RustDesk options to the wanted values (workstation role, platform#173).
#   rustdesk-options.sh --check|--apply key=value...
# Prints "CHANGED key" for each key that differs (set with --apply, only
# reported with --check), then restarts the service if --apply changed one.
# It never reads or prints the password or the two-factor secret.
set -euo pipefail

mode=${1:-}
shift || true
case "$mode" in --check | --apply) ;; *) echo "usage: $0 --check|--apply key=value..." >&2; exit 2 ;; esac
[ "$(id -u)" -eq 0 ] || { echo "rustdesk-options: run as root" >&2; exit 1; }

changed=0
for pair in "$@"; do
	key=${pair%%=*}
	want=${pair#*=}
	have=$(rustdesk --option "$key" 2>/dev/null | tail -n 1)
	if [ "$have" != "$want" ]; then
		echo "CHANGED $key"
		changed=1
		if [ "$mode" = --apply ]; then
			rustdesk --option "$key" "$want" >/dev/null
			now=$(rustdesk --option "$key" 2>/dev/null | tail -n 1)
			[ "$now" = "$want" ] || { echo "rustdesk-options: $key did not take" >&2; exit 1; }
		fi
	fi
done

if [ "$mode" = --apply ] && [ "$changed" -eq 1 ]; then
	systemctl restart rustdesk
fi
