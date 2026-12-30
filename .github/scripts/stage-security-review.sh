#!/usr/bin/env bash
# Stage upstream openclaw security-review scripts for
# .github/workflows/security-review.yml.
#
# Usage: stage-security-review.sh <upstream checkout> [--with-runtime]
#
# Copies upstream scripts/github and scripts/lib/bounded-response.mjs into the
# workspace, then renames the three upstream status names to Platform's. The
# names are the only change. It fails closed unless exactly the 9 known uses
# change and no openclaw/ status name is left in any guard script, so an upstream change that adds
# or moves a use stops the workflow instead of publishing the wrong status.
# With --with-runtime it also copies upstream's setup-security-review action.
# Delete the rename when upstream reads the context names from configuration.
set -euo pipefail

src="${1:?upstream checkout path}"
mode="${2:-}"
expected=9
pattern='"openclaw/(ci-gate|security-sensitive-review|dependency-review)"'
files=(guard-review.mjs guard-shared.mjs security-review.mjs security-review-event.mjs)

mkdir -p scripts/github scripts/lib
cp -R "$src/scripts/github/." scripts/github/
cp "$src/scripts/lib/bounded-response.mjs" scripts/lib/

before=0
for f in "${files[@]}"; do
  n="$({ grep -oE "$pattern" "scripts/github/$f" || true; } | wc -l)"
  before=$((before + n))
done
if [ "$before" -ne "$expected" ]; then
  echo "::error::Expected $expected upstream status names in the security-review scripts, found $before. Review the upstream change and update this script."
  exit 1
fi

for f in "${files[@]}"; do
  sed -i -E 's#"openclaw/(ci-gate|security-sensitive-review|dependency-review)"#"platform/\1"#g' "scripts/github/$f"
done

# Any remaining upstream name in any script the guard loads, quoted or not.
guard_files=(scripts/github/security-review*.mjs scripts/github/guard-*.mjs scripts/github/dependency-guard.mjs scripts/github/security-sensitive-guard.mjs)
left="$({ grep -ohE 'openclaw/(ci-gate|security-sensitive-review|dependency-review)' "${guard_files[@]}" || true; } | wc -l)"
after="$({ grep -ohE '"platform/(ci-gate|security-sensitive-review|dependency-review)"' "${files[@]/#/scripts/github/}" || true; } | wc -l)"
if [ "$left" -ne 0 ] || [ "$after" -ne "$expected" ]; then
  echo "::error::Status rename incomplete: $left upstream names left, $after Platform names."
  exit 1
fi
echo "Renamed $after status names to platform/*."

if [ "$mode" = "--with-runtime" ]; then
  mkdir -p .github/actions
  cp -R "$src/.github/actions/setup-security-review" .github/actions/
fi

# Bridge the private ruleset migration. Preserve the original combined status
# until both contexts are required. The upstream writer still validates each
# success, including duplicate heads and per-context status limits.
shared=scripts/github/guard-shared.mjs
signature='export async function publishGuardStatus(guard, state, description) {'
test "$(grep -Fxc "$signature" "$shared")" = 1
test "$(grep -Fxc '    "platform/ci-gate",' "$shared")" = 1
sed -i -e 's/^export async function publishGuardStatus(/async function publishOneStatus(/' \
       -e '/^    "platform\/ci-gate",$/a\    "platform/security-gate",' "$shared"
cat >> "$shared" <<'JS'

export async function publishGuardStatus(guard, state, description) {
  if (guard.context !== "platform/ci-gate") {
    return publishOneStatus(guard, state, description);
  }
  const security = { ...guard, context: "platform/security-gate" };
  // Clear stale success on the enforced name first. Never clear the old
  // gate to green until publication on the new name has succeeded.
  if (state === "success") {
    await publishOneStatus(security, state, description);
    await publishOneStatus(guard, state, description);
  } else {
    const writes = await Promise.allSettled(
      [guard, security].map((item) => publishOneStatus(item, state, description)),
    );
    const failure = writes.find((result) => result.status === "rejected");
    if (failure) throw failure.reason;
  }
}
JS
