#!/usr/bin/env bash
set -euo pipefail

kit=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
archive=cato-openclaw-runtime-2026.12.4.tar.gz
runtime_dir=${CATO_RUNTIME_DIR:-$kit}
archive_sha=7823c2ef8f804bee52ac14cf99c1df308536aabff320760c902fd62062d86079
ollama_version=0.40.21
ollama_sha=cd138f8e33433ad7d5c227859e7dc04f6333e69fb1ad1729da5d972602064d7b
weights_sha=e2d03e8c92ac21cff0e3309b95f40dfd27d1825184f0d2bc09db249797273639
projector_sha=2c165c78790e78a3f45a2d1e9e931083e52ee69d45ff2a0dc9c281fdf1a666e7
hf=https://huggingface.co/unsloth/Inkling-2-Mini-GGUF
hf_commit=8078d149286eec7193795413b9e0643da6d11fa1
ollama_user=arcforge-local-ollama
pilot=arcforge-local-pilot
pilot_home=/home/$pilot
local_state=$pilot_home/.openclaw
ollama_state=/var/lib/$ollama_user
ollama_runtime=/opt/arcforge-local-ollama/$ollama_version
ollama_unit=arcforge-local-ollama.service
gateway_unit=arcforge-local-gateway-pilot.service

generate_config() {
    python3 - <<'PY'
import json
import secrets
model = 'inkling-2-mini:q3_k_xl'
entry = {
    'id': model, 'name': 'Inkling 2 Mini 3-bit (Local)', 'api': 'ollama',
    'reasoning': True, 'input': ['text'], 'contextWindow': 131072,
    'contextTokens': 131072, 'maxTokens': 4096,
    'cost': {'input': 0, 'output': 0, 'cacheRead': 0, 'cacheWrite': 0},
    'params': {'num_ctx': 131072, 'num_gpu': 999, 'num_batch': 512, 'keep_alive': '15m'},
}
config = {
    'gateway': {'mode': 'local', 'bind': 'loopback', 'port': 18789,
                'auth': {'mode': 'token', 'token': secrets.token_urlsafe(32)}},
    'agents': {'defaults': {'model': {'primary': f'ollama/{model}'}}},
    'models': {'providers': {'ollama': {
        'baseUrl': 'http://127.0.0.1:11434', 'apiKey': 'ollama-local',
        'api': 'ollama', 'timeoutSeconds': 360, 'models': [entry],
    }}},
}
print(json.dumps(config, indent=2))
PY
}

fail() { printf '%s\n' "$*" >&2; exit 1; }

verify_archive() {
    printf '%s  %s\n' "$archive_sha" "$1" | sha256sum --check
}

if [[ ${1:-} == --check ]]; then
    scratch=$(mktemp -d)
    trap 'rm -rf -- "$scratch"' EXIT
    cp -- "$runtime_dir/$archive" "$scratch/$archive"
    verify_archive "$scratch/$archive"
    tar -xzf "$scratch/$archive" -C "$scratch" bin/bun share/arcforge-openclaw/package
    generate_config > "$scratch/config.json"
    OPENCLAW_CONFIG_PATH="$scratch/config.json" OPENCLAW_STATE_DIR="$scratch/state" \
      "$scratch/bin/bun" "$scratch/share/arcforge-openclaw/package/node_modules/openclaw/openclaw.mjs" config validate
    "$scratch/bin/bun" "$scratch/share/arcforge-openclaw/package/node_modules/openclaw/openclaw.mjs" --version
    exit 0
fi

[[ $# == 0 ]] || fail "Usage: $0 [--check]"
[[ $EUID == 0 ]] || fail 'Run as root in the fresh WSL distribution.'
[[ $(uname -m) == x86_64 && $(ps -p 1 -o comm=) == systemd ]] ||
    fail 'This kit requires x86-64 WSL2 with systemd enabled.'
[[ -x /usr/lib/wsl/lib/nvidia-smi && -e /dev/dxg ]] || fail 'WSL cannot see the NVIDIA GPU.'
/usr/lib/wsl/lib/nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
for prog in curl zstd tar python3 sha256sum ss; do
    command -v "$prog" >/dev/null || fail "Missing prerequisite: $prog"
done
for name in "$pilot" "$ollama_user"; do
    if getent passwd "$name" >/dev/null; then fail "This WSL instance already has the $name user."; fi
done
for path in "$pilot_home" "$ollama_state" "$ollama_runtime" "/etc/systemd/system/$ollama_unit" "/etc/systemd/system/$gateway_unit"; do
    [[ ! -e "$path" ]] || fail "Target already exists: $path"
done
[[ -z $(ss -ltnH 'sport = :11434 or sport = :18789') ]] ||
    fail 'Ollama or Gateway port is already in use.'
scratch=$(mktemp -d /var/tmp/cato-inkling.XXXXXXXX)
trap 'rm -rf -- "$scratch"' EXIT
cp -- "$runtime_dir/$archive" "$scratch/$archive"
verify_archive "$scratch/$archive"
cache=/var/cache/arcforge-cato-inkling
[[ ! -L "$cache" ]] || fail 'The download cache must be a private Linux directory.'
install -d -m 0700 -- "$cache"
[[ $(stat -c '%u:%a' "$cache") == 0:700 ]] || fail 'The download cache must be root-owned and mode 0700.'

fetch_verified() {
    local url=$1 sha=$2 file=$3
    if [[ ! -f "$file" ]]; then
        curl --fail --location --retry 4 --continue-at - --output "$file.partial" "$url"
        if ! printf '%s  %s\n' "$sha" "$file.partial" | sha256sum --check; then
            rm -- "$file.partial"
            fail "Download failed checksum verification: $file"
        fi
        mv -- "$file.partial" "$file"
    else
        printf '%s  %s\n' "$sha" "$file" | sha256sum --check
    fi
}

ollama_archive=$cache/ollama-linux-amd64-$ollama_version.tar.zst
fetch_verified "https://github.com/ollama/ollama/releases/download/v$ollama_version/ollama-linux-amd64.tar.zst" \
    "$ollama_sha" "$ollama_archive"
fetch_verified "$hf/resolve/$hf_commit/Inkling-2-Mini-UD-Q3_K_XL.gguf" "$weights_sha" "$cache/sha256-$weights_sha"
fetch_verified "https://huggingface.co/v2/unsloth/Inkling-2-Mini-GGUF/blobs/sha256:$projector_sha" \
    "$projector_sha" "$cache/sha256-$projector_sha"

useradd --system --user-group --home-dir "$ollama_state" --shell /usr/sbin/nologin "$ollama_user"
useradd --create-home --user-group --shell /bin/bash "$pilot"
chmod 0700 "$pilot_home"
install -d -m 0755 "$ollama_runtime"
cp -- "$ollama_archive" "$scratch/ollama.tar.zst"
printf '%s  %s\n' "$ollama_sha" "$scratch/ollama.tar.zst" | sha256sum --check
tar --zstd -xf "$scratch/ollama.tar.zst" --no-same-owner -C "$ollama_runtime"
install -d -m 0700 -o "$ollama_user" -g "$ollama_user" "$ollama_state" "$ollama_state/models" "$ollama_state/models/blobs"
for digest in "$weights_sha" "$projector_sha"; do
    blob=$cache/sha256-$digest
    installed_blob=$ollama_state/models/blobs/sha256-$digest
    install -m 0600 -o "$ollama_user" -g "$ollama_user" "$blob" "$installed_blob"
    printf '%s  %s\n' "$digest" "$installed_blob" | sha256sum --check
done
cat > "/etc/systemd/system/$ollama_unit" <<EOF
[Unit]
Description=Cato local Ollama (Inkling 2 Mini)
After=network-online.target

[Service]
User=$ollama_user
WorkingDirectory=$ollama_state
Environment="LD_LIBRARY_PATH=/usr/lib/wsl/lib"
Environment="OLLAMA_HOST=127.0.0.1:11434"
Environment="OLLAMA_MODELS=$ollama_state/models"
Environment="OLLAMA_NO_CLOUD=1"
Environment="OLLAMA_NOPRUNE=true"
Environment="OLLAMA_NUM_PARALLEL=2"
Environment="OLLAMA_FLASH_ATTENTION=1"
Environment="OLLAMA_KV_CACHE_TYPE=q8_0"
ExecStart=$ollama_runtime/bin/ollama serve
Restart=on-failure
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true
UMask=0077

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now "$ollama_unit"

python3 - "$weights_sha" "$projector_sha" "$ollama_version" <<'PY'
import json
import sys
import time
from urllib.request import Request, urlopen

sha, projector, version = sys.argv[1:]
base = 'http://127.0.0.1:11434/api/'
for _ in range(60):
    try:
        with urlopen(base+'version', timeout=2) as response:
            assert json.load(response)['version'] == version
        break
    except OSError:
        time.sleep(1)
else:
    raise SystemExit('Ollama did not become ready')

body = {
    'model': 'inkling-2-mini:q3_k_xl',
    'files': {'Inkling-2-Mini-UD-Q3_K_XL.gguf': 'sha256:'+sha, 'mmproj.gguf': 'sha256:'+projector},
    'renderer': 'inkling2', 'parser': 'inkling2', 'stream': False,
}
request = Request(base+'create', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
with urlopen(request, timeout=120) as response:
    result = json.load(response)
assert result.get('status') == 'success', result
PY

install -d -m 0700 -o "$pilot" -g "$pilot" "$pilot_home/.local" "$local_state"
tar -xzf "$scratch/$archive" --no-same-owner -C "$pilot_home/.local"
chown -R "$pilot:$pilot" "$pilot_home/.local"
generate_config | runuser -u "$pilot" -- bash -c 'umask 077; cat > "$1"' _ "$local_state/openclaw.json"
pilot_cli=(runuser -u "$pilot" -- "$pilot_home/.local/bin/openclaw")
"${pilot_cli[@]}" config validate
"${pilot_cli[@]}" plugins install '@martian-engineering/lossless-claw@1.3.0' --accept-capabilities
"${pilot_cli[@]}" config set plugins.slots.contextEngine lossless-claw
"${pilot_cli[@]}" config set plugins.entries.lossless-claw.hooks.allowConversationAccess true --strict-json
"${pilot_cli[@]}" config validate

cat > "/etc/systemd/system/$gateway_unit" <<EOF
[Unit]
Description=Cato local OpenClaw Gateway
After=$ollama_unit
Wants=$ollama_unit

[Service]
User=$pilot
WorkingDirectory=$pilot_home
Environment=PATH=$pilot_home/.local/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=$pilot_home/.local/bin/openclaw gateway run
Restart=on-failure
RestartSec=4
NoNewPrivileges=true
PrivateTmp=true
UMask=0077

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now "$gateway_unit"
for _ in {1..60}; do
    if curl -fsS --max-time 2 http://127.0.0.1:18789/readyz 2>/dev/null |
        python3 -c 'import json,sys; sys.exit(not json.load(sys.stdin).get("ready"))' 2>/dev/null; then
        "${pilot_cli[@]}" models list --local --provider ollama
        printf '%s\n' 'Gateway ready on loopback port 18789.'
        exit 0
    fi
    sleep 1
done
fail 'Gateway did not become ready. Check its journal.'
