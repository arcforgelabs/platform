#!/usr/bin/env bash
set -euo pipefail
umask 077

pilot=arcforge-local-pilot
cli=/home/$pilot/.local/bin/openclaw
[[ $(id -un) == "$pilot" ]] || {
    echo "Run as $pilot, for example with sudo -H -u $pilot." >&2
    exit 1
}
kit=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
recipient_dir=$kit/../../../secrets/age-recipients
command -v age >/dev/null
command -v age-plugin-yubikey >/dev/null
recipients=()
for key in keychain safe offsite; do
    file=$recipient_dir/yubikey-$key.txt
    if ! grep -q '^age1yubikey1' "$file"; then
        printf 'Missing YubiKey recipient: %s\n' "$file" >&2
        exit 1
    fi
    recipients+=(-R "$file")
done
base=/home/$pilot/cato-recovery
install -d -m 0700 "$base"
dest=$(mktemp -d "$base/.staging.XXXXXXXX")
trap 'rm -rf -- "$dest"' EXIT
"$cli" backup create --output "$dest" --verify --json > "$dest/backup-result.json"
python3 - "$dest/lcm.sqlite" <<'PY'
from pathlib import Path
from contextlib import closing
import sqlite3
import sys

source = (Path.home() / '.openclaw' / 'lcm.db').as_uri() + '?mode=ro'
with closing(sqlite3.connect(source, uri=True)) as live, closing(sqlite3.connect(sys.argv[1])) as copy:
    live.backup(copy)
    if copy.execute('PRAGMA journal_mode=DELETE').fetchone() != ('delete',):
        raise SystemExit('Could not make a standalone Lossless Claw snapshot')
    if copy.execute('PRAGMA quick_check').fetchone() != ('ok',):
        raise SystemExit('Lossless Claw snapshot failed integrity check')
PY
(
    cd "$dest"
    sha256sum ./*.tar.gz ./lcm.sqlite > SHA256SUMS
    sha256sum --check SHA256SUMS
)
filename="cato-$(date -u +%Y%m%dT%H%M%SZ)-${dest##*.}.tar.gz.age"
(cd "$dest" && tar -czf - -- ./*.tar.gz ./lcm.sqlite ./SHA256SUMS) |
    age "${recipients[@]}" -o "$dest/$filename"
mv -- "$dest/$filename" "$base/$filename"
printf 'Verified and encrypted private backup: %s\n' "$base/$filename"
