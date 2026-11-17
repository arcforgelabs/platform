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
  # Gateway-side tools.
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

# A box with its ClawRouter key: the stock clawrouter provider, the plan's
# routing default model, memory search through the router and the audio
# transcription entry must pass the release too.
home="$work/home-clawrouter"
mkdir -p "$home/.openclaw"
ANSIBLE_LOCALHOST_WARNING=false ansible localhost -c local -i localhost, \
  -m ansible.builtin.copy \
  -a "dest=$home/.openclaw/openclaw.json content={{ lookup('ansible.builtin.template', '$role/templates/recommended-setup.json.j2') }}" \
  -e "@$role/tests/recommended-setup-vars.yml" -e openclaw_gateway_has_clawrouter_key=true -e openclaw_gateway_clawrouter_audio=true -e openclaw_gateway_clawrouter_model=openai/gpt-6-luna -e openclaw_gateway_clawrouter_embedding_model=openai/text-embedding-3-large \
  -e openclaw_gateway_clawrouter_url=https://clawrouter.example.com -e ansible_python_interpreter=auto_silent >/dev/null
if HOME="$home" OPENCLAW_STATE_DIR="$home/.openclaw" OPENCLAW_CONFIG_PATH="$home/.openclaw/openclaw.json" "${openclaw[@]}" config validate >"$work/out" 2>&1 &&
  node -e '
    const c = JSON.parse(require("fs").readFileSync(process.argv[1], "utf8"));
    const p = c.models.providers.clawrouter, m = c.tools.media;
    if (p.baseUrl !== "https://clawrouter.example.com" || p.apiKey.id !== "/clawrouter/apiKey" ||
        c.agents.defaults.model.primary !== "clawrouter/openai/gpt-6-luna" ||
        c.memory.search.model !== "openai/text-embedding-3-large" || c.memory.search.remote.baseUrl !== "https://clawrouter.example.com/v1/" ||
        c.memory.search.remote.apiKey.id !== "/clawrouter/apiKey" ||
        m.models[0].provider !== "clawrouter" || m.models[0].model !== "gpt-4o-transcribe" || !m.audio.enabled) process.exit(1);' \
    "$home/.openclaw/openclaw.json" 2>>"$work/out"; then
  echo "PASS clawrouter box"
else
  echo "FAIL clawrouter box"
  grep -v -i 'experimentalwarning\|trace-warnings' "$work/out" || true
  fail=1
fi

# A box with a phone block and its Twilio sub-account
# (docs/plans/customer-phone-numbers.md): the stock voice-call plugin entry must
# pass the release too, with the token as a SecretRef and the box's voice host.
home="$work/home-voice"
mkdir -p "$home/.openclaw"
ANSIBLE_LOCALHOST_WARNING=false ansible localhost -c local -i localhost, \
  -m ansible.builtin.copy \
  -a "dest=$home/.openclaw/openclaw.json content={{ lookup('ansible.builtin.template', '$role/templates/recommended-setup.json.j2') }}" \
  -e "@$role/tests/recommended-setup-vars.yml" \
  -e '{"openclaw_gateway_customer": {"id": "c0test", "phone": {"number": "+61871234567"}}, "openclaw_gateway_twilio_account_sid": "AC11111111111111111111111111111111"}' \
  -e ansible_python_interpreter=auto_silent >/dev/null
if HOME="$home" OPENCLAW_STATE_DIR="$home/.openclaw" OPENCLAW_CONFIG_PATH="$home/.openclaw/openclaw.json" "${openclaw[@]}" config validate >"$work/out" 2>&1 &&
  node -e '
    const v = JSON.parse(require("fs").readFileSync(process.argv[1], "utf8")).plugins.entries["voice-call"];
    const c = v.config;
    if (!v.enabled || c.provider !== "twilio" || c.twilio.authToken.id !== "/voiceCall/twilioAuthToken" ||
        c.publicUrl !== "https://c0test-voice.arcforge.space/voice/webhook" || c.serve.bind !== "127.0.0.1" ||
        c.serve.port !== 3334 || c.fromNumber !== "+61871234567" || c.skipSignatureVerification) process.exit(1);' \
    "$home/.openclaw/openclaw.json" 2>>"$work/out"; then
  echo "PASS voice box"
else
  echo "FAIL voice box"
  grep -v -i 'experimentalwarning\|trace-warnings' "$work/out" || true
  fail=1
fi

# An Arc Forge sign-in box (customers/README.md, version 2): exact allowUsers,
# box administrators and member as the default role must pass the release too.
home="$work/home-arcforge"
mkdir -p "$home/.openclaw"
ANSIBLE_LOCALHOST_WARNING=false ansible localhost -c local -i localhost, \
  -m ansible.builtin.copy \
  -a "dest=$home/.openclaw/openclaw.json content={{ lookup('ansible.builtin.template', '$role/templates/recommended-setup.json.j2') }}" \
  -e "@$role/tests/recommended-setup-vars.yml" \
  -e '{"openclaw_gateway_identity": {"id": "b4x9tz", "login": "arcforge", "agent_name": "Test", "support_email": "support@example.com"}, "openclaw_gateway_box_users": {"users": ["ann@example.com"], "administrators": ["bob@example.com"]}}' \
  -e ansible_python_interpreter=auto_silent >/dev/null
if HOME="$home" OPENCLAW_STATE_DIR="$home/.openclaw" OPENCLAW_CONFIG_PATH="$home/.openclaw/openclaw.json" "${openclaw[@]}" config validate >"$work/out" 2>&1; then
  echo "PASS arcforge box"
else
  echo "FAIL arcforge box"
  grep -v -i 'experimentalwarning\|trace-warnings' "$work/out" || true
  fail=1
fi
exit "$fail"
