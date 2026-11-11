#!/usr/bin/env bash
# The recommended setup must pass `openclaw config validate` on the pinned
# OpenClaw release, with and without the OpenAI memory key. A key that the
# release does not know stops the Gateway, so a version bump runs this first.
# Needs: ansible, Node 24 or later, npm. Synthetic customer only.
set -euo pipefail

role="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$role/tests/test-memory-scope.py"
version="$(awk '$1 == "openclaw_gateway_version:" {print $2}' "$role/defaults/main.yml")"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

npm install --prefix "$work/oc" --no-audit --no-fund --ignore-scripts --silent "openclaw@$version"
openclaw=("node" "$work/oc/node_modules/openclaw/openclaw.mjs")
echo "OpenClaw: $("${openclaw[@]}" --version 2>/dev/null | tail -n 1)"

fail=0
for openai in false true; do
  home="$work/home-$openai"
  mkdir -p "$home/.openclaw"
  ANSIBLE_LOCALHOST_WARNING=false ansible localhost -c local -i localhost, \
    -m ansible.builtin.copy \
    -a "dest=$home/.openclaw/openclaw.json content={{ lookup('ansible.builtin.template', '$role/templates/recommended-setup.json.j2') }}" \
    -e "@$role/tests/recommended-setup-vars.yml" -e "openclaw_gateway_has_openai_key=$openai" -e ansible_python_interpreter=auto_silent >/dev/null
  if HOME="$home" OPENCLAW_STATE_DIR="$home/.openclaw" OPENCLAW_CONFIG_PATH="$home/.openclaw/openclaw.json" "${openclaw[@]}" config validate >"$work/out" 2>&1; then
    echo "PASS openai_key=$openai"
  else
    echo "FAIL openai_key=$openai"
    grep -v -i 'experimentalwarning\|trace-warnings' "$work/out" || true
    fail=1
    continue
  fi
  # The main chat is sandboxed, with a writable agent folder and the
  # Gateway-side tools (platform#569).
  if HOME="$home" OPENCLAW_STATE_DIR="$home/.openclaw" OPENCLAW_CONFIG_PATH="$home/.openclaw/openclaw.json" "${openclaw[@]}" sandbox explain --json >"$work/explain" 2>"$work/out" &&
    node -e '
      const p = JSON.parse(require("fs").readFileSync(process.argv[1], "utf8")).sandbox;
      const need = ["memory_search", "web_search", "automations", "skill_workshop"];
      const miss = need.filter((t) => !p.tools.allow.includes(t) || p.tools.deny.includes(t));
      const gateway = p.tools.allow.includes("gateway");
      if (!p.sessionIsSandboxed || p.workspaceAccess !== "rw" || miss.length || gateway) {
        console.error("sandboxed=" + p.sessionIsSandboxed + " workspaceAccess=" + p.workspaceAccess + " missing=" + miss.join(",") + " gateway=" + gateway);
        process.exit(1);
      }' "$work/explain" 2>>"$work/out"; then
    echo "PASS sandbox openai_key=$openai"
  else
    echo "FAIL sandbox openai_key=$openai"
    grep -v -i 'experimentalwarning\|trace-warnings' "$work/out" || true
    fail=1
  fi
done

# The customer holds the backup passphrase: the rendered config reads it from
# the stock secret store, and that exact reference opens storage on the pinned
# release. A filesystem location stands in for R2; the passphrase ref is the
# rendered one. Synthetic phrases only.
home="$work/home-false"
export HOME="$home" OPENCLAW_STATE_DIR="$home/.openclaw" OPENCLAW_CONFIG_PATH="$home/.openclaw/openclaw.json"
mkdir -p "$work/archive"
if node -e '
    const fs = require("fs"), [path, archive] = process.argv.slice(1);
    const c = JSON.parse(fs.readFileSync(path, "utf8"));
    const ref = c.storage.locations.offsite.encryption.passphrase;
    if (JSON.stringify(ref) !== JSON.stringify({source: "store", provider: "default", id: "OPENCLAW_STORAGE_PASSPHRASE"})) {
      console.error("passphrase ref: " + JSON.stringify(ref)); process.exit(1);
    }
    c.storage.locations.offsite = {provider: "filesystem", settings: {path: archive}, encryption: {passphrase: ref}};
    fs.writeFileSync(path, JSON.stringify(c));' "$OPENCLAW_CONFIG_PATH" "$work/archive" 2>"$work/out" &&
  ! "${openclaw[@]}" storage init offsite >"$work/out" 2>&1 &&
  printf 'synthetic-customer-phrase-A' | "${openclaw[@]}" secrets store set OPENCLAW_STORAGE_PASSPHRASE --kind secret --value-file - >>"$work/out" 2>&1 &&
  { "${openclaw[@]}" secrets store get OPENCLAW_STORAGE_PASSPHRASE >>"$work/out" 2>&1; [ $? -eq 2 ]; } &&
  "${openclaw[@]}" storage init offsite >>"$work/out" 2>&1 &&
  "${openclaw[@]}" storage test offsite >>"$work/out" 2>&1 &&
  printf 'synthetic-customer-phrase-B' | "${openclaw[@]}" secrets store set OPENCLAW_STORAGE_PASSPHRASE --kind secret --value-file - >>"$work/out" 2>&1 &&
  ! "${openclaw[@]}" storage init offsite >>"$work/out" 2>&1 &&
  grep -q -i 'wrong encryption passphrase' "$work/out" &&
  ! grep -q 'synthetic-customer-phrase' "$work/out"; then
  echo "PASS customer-held backup passphrase (store ref, write-only, wrong one refused)"
else
  echo "FAIL customer-held backup passphrase"
  grep -v -i 'experimentalwarning\|trace-warnings' "$work/out" || true
  fail=1
fi
exit "$fail"
