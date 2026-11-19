#!/usr/bin/env bash
# Hosted proof only. All APT/dpkg and synthetic archive writes stay in the container.
set -euo pipefail
[[ -f /.dockerenv && $(id -u) == 0 ]] &&
  awk '$5 == "/role" && $6 ~ /(^|,)ro(,|$)/ { found=1 } END { exit !found }' /proc/self/mountinfo || {
    echo 'Run only in the disposable Docker fixture with /role mounted read-only' >&2
    exit 2
  }
case "${1-}" in
  single-install | dependency-refusal) scenario=$1 ;;
  *) echo 'Expected single-install or dependency-refusal' >&2; exit 2 ;;
esac
. /etc/os-release
[[ "$ID" == ubuntu && "$VERSION_ID" == 24.04 ]]
export LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive
cd "$(mktemp -d)"
chmod 755 . # APT acquires index files as _apt.

apt-get -o APT::Update::Error-Mode=any update -qq
setup=(python3-apt)
if [[ "$scenario" == dependency-refusal ]]; then setup+=(apt-utils); fi
apt-get install -y -qq --no-install-recommends "${setup[@]}"
/usr/bin/python3 -I - <<'PY' >worker.py
import ast
import sys
from pathlib import Path

path = Path('/role/files/platform-customer-gateway')
workers = [node.value for node in ast.parse(path.read_bytes()).body
           if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and
               target.id == 'BUBBLEWRAP_ONLY' for target in node.targets)]
if len(workers) != 1 or not isinstance(workers[0], ast.Constant) or not isinstance(workers[0].value, str):
    raise SystemExit('Expected exactly one literal BUBBLEWRAP_ONLY worker')
sys.stdout.buffer.write(workers[0].value.encode('utf-8'))
PY
sha256sum worker.py
dpkg-query -W apt dpkg python3-apt

if [[ "$scenario" == dependency-refusal ]]; then
  # Noble's real dependencies are already satisfied. Build a separate test-only
  # archive that presents an installable candidate with one unmet hard Depends.
  # Its local trust and Origin are confined to this negative-case container;
  # the positive case uses only the stock signed Noble archive.
  arch=$(dpkg --print-architecture)
  index="dists/proof/main/binary-$arch"
  mkdir -p archive/pool "archive/$index"
  build_fixture() {
    local name=$1 dep=${2-}
    mkdir -p "$name/DEBIAN"
    {
      printf 'Package: %s\nVersion: 99:1\nArchitecture: %s\n' "$name" "$arch"
      printf 'Maintainer: Platform CI <ci@example.invalid>\nDescription: Disposable dependency fixture\n'
      if [[ -n "$dep" ]]; then printf 'Depends: %s\n' "$dep"; fi
    } >"$name/DEBIAN/control"
    dpkg-deb --root-owner-group --build "$name" "archive/pool/$name.deb"
  }
  build_fixture platform-proof-dependency
  build_fixture bubblewrap platform-proof-dependency
  (
    cd archive
    apt-ftparchive packages pool >"$index/Packages"
    apt-ftparchive -o APT::FTPArchive::Release::Origin=Ubuntu \
      -o APT::FTPArchive::Release::Codename=proof release dists/proof >Release
    mv Release dists/proof/Release
  )
  source_file=/etc/apt/sources.list.d/bubblewrap-proof.list
  printf 'deb [trusted=yes] file:%s/archive proof main\n' "$PWD" >"$source_file"
  apt-get -o "Dir::Etc::sourcelist=$source_file" -o Dir::Etc::sourceparts=- \
    -o APT::Get::List-Cleanup=0 -o APT::Update::Error-Mode=any update -qq
fi

# Verify the input independently: APT's normal resolver must have exactly the
# expected plan. A missing candidate or unrelated broken package is not proof.
audit=$(dpkg --audit)
[[ -z "$audit" && ! -e /usr/bin/bwrap ]]
apt-cache policy bubblewrap
apt-get -s --no-install-recommends install bubblewrap | tee plan
awk '/^Inst / { print $2 }' plan | sort >planned-installs
if [[ "$scenario" == single-install ]]; then
  printf 'bubblewrap\n' >expected-installs
else
  printf 'bubblewrap\nplatform-proof-dependency\n' >expected-installs
fi
diff -u expected-installs planned-installs
if grep -E '^Remv ' plan; then exit 1; fi

inventory() {
  dpkg-query -W -f='${Package}\t${Architecture}\t${Version}\t${db:Status-Abbrev}\n' | sort
}
inventory >before
cp /var/log/dpkg.log before.log
apt-mark showauto | sort >before.auto
# The production SSH worker receives these exact bytes over stdin with -I.
status=0
time /usr/bin/python3 -I - <worker.py >worker.log 2>&1 || status=$?
cat worker.log
inventory >after
audit=$(dpkg --audit)
[[ -z "$audit" ]]
log_offset=$(wc -l <before.log)
tail -n "+$((log_offset + 1))" /var/log/dpkg.log | tee transaction.log

if [[ "$scenario" == single-install ]]; then
  [[ "$status" == 0 ]]
  grep -Fx 'bubblewrap-only: installed' worker.log
  bwrap_version=$(/usr/bin/bwrap --version)
  grep -Fx -- "$bwrap_version" worker.log
  installed=$(dpkg-query -W -f='${Package}\t${Architecture}\t${Version}\t${db:Status-Abbrev}' bubblewrap)
  [[ "$installed" == *$'\tii ' ]]
  { cat before; printf '%s\n' "$installed"; } | sort >expected
  diff -u expected after
  awk '$3 ~ /^(install|upgrade|remove|purge)$/ { print $3, $4 }' transaction.log >actual-actions
  printf 'install bubblewrap:%s\n' "$(dpkg --print-architecture)" >expected-actions
  diff -u expected-actions actual-actions
  printf 'PASS: only this package was installed: %s\n' "$installed"
else
  [[ "$status" == 1 && ! -e /usr/bin/bwrap ]]
  grep -Fx 'bubblewrap-only: not a single-package install; stopped before install' worker.log
  diff -u before after
  cmp before.log /var/log/dpkg.log
  apt-mark showauto | sort >after.auto
  diff -u before.auto after.auto
  echo 'PASS: dependency-changing plan refused; dpkg inventory and journal and APT marks unchanged'
fi
