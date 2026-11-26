#!/usr/bin/env bash
# Local proof for managed-repo-github-auth.sh: a Haven-shaped home with the
# global gh helper, no default gh login and one agent-managed gh profile.
# Uses the real git and gh with a fake token; no network access is needed.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
script="$here/managed-repo-github-auth.sh"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp/home"
mkdir -p "$HOME"
fake_token=gho_fakeTokenForLocalTestOnly000000000000

# Haven's global config, as `gh auth setup-git` writes it.
git config --global --add credential.https://github.com.helper ''
git config --global --add credential.https://github.com.helper '!gh auth git-credential'

hash=$(printf %s arc | sha256sum | cut -d' ' -f1)
profile="$HOME/.openclaw/credentials/github/agents/$hash/profile-one"
mkdir -p "$profile"
printf 'github.com:\n    user: test-user\n    oauth_token: %s\n    git_protocol: https\n' "$fake_token" >"$profile/hosts.yml"

repo="$HOME/.openclaw/projects/0123456789abcdef/platform"
git init -q "$repo"
git -C "$repo" remote add origin https://github.com/arcforgelabs/platform.git
other="$HOME/.openclaw/projects/fedcba9876543210/other"
git init -q "$other"
git -C "$other" remote add origin https://github.com/someone/other.git

fill() {
  printf 'protocol=https\nhost=github.com\n\n' |
    env -i HOME="$HOME" PATH="$PATH" GIT_TERMINAL_PROMPT=0 git -C "$repo" credential fill 2>/dev/null |
    sed -n 's/^password=//p'
}

fail() { echo "FAIL: $*" >&2; exit 1; }

[ -z "$(fill)" ] || fail "a sign-in existed before apply"

out=$("$script" check 2>&1 || true)
grep -q 'helper=absent' <<<"$out" || fail "check did not report absent: $out"
[ -z "$(git -C "$repo" config --local --get-all credential.https://github.com.helper || true)" ] || fail "check wrote config"

"$script" apply >/dev/null 2>&1 || true # the live ls-remote fails offline; the helper is checked below
[ "$(fill)" = "$fake_token" ] || fail "gateway-style credential fill did not return the agent token"
grep -q "$fake_token" "$repo/.git/config" && fail "token written to repo config"
grep -q 'profile-one' "$repo/.git/config" && fail "profile name written to repo config"

[ -z "$(git -C "$other" config --local --get-all credential.https://github.com.helper || true)" ] || fail "repo outside REPOS was changed"

# Idempotent: a second apply leaves one reset and one helper.
"$script" apply >/dev/null 2>&1 || true
[ "$(git -C "$repo" config --local --get-all credential.https://github.com.helper | wc -l)" -eq 2 ] || fail "apply not idempotent"

# A reconnect that renames the profile still works.
mv "$profile" "${profile%/*}/profile-two"
[ "$(fill)" = "$fake_token" ] || fail "renamed profile not found"

# Two profiles: stop, the choice would be a guess.
mkdir -p "${profile%/*}/profile-three" && cp "${profile%/*}/profile-two/hosts.yml" "${profile%/*}/profile-three/"
if "$script" check >/dev/null 2>&1; then fail "check passed with two profiles"; fi
rm -rf "${profile%/*}/profile-three"

# No profile: stop before any write.
rm -rf "$HOME/.openclaw/credentials"
if "$script" check >/dev/null 2>&1; then fail "check passed with no profile"; fi

echo "PASS managed-repo-github-auth"
