"""Merge provider secrets into ~/.arcforge/secrets.json, mode 0600.

The file sits outside the OpenClaw state folder (~/.openclaw), because every
stock `openclaw backup create` takes the whole state folder: box keys must not
travel in a backup or an Export download (platform#1052). A file left at the
old path ~/.openclaw/secrets.json is read once and copied here; the role
removes the old copy after the new config (which names the new path) is
valid, so the running Gateway never points at a missing file.

Reads a JSON object on stdin: {"tunnel_token", "r2_access_key_id",
"r2_secret_access_key", "backup_passphrase", "backup_prefix"} and, for a box
with a ClawRouter policy, "clawrouter_api_key" (the box's router key that
platform-clawrouter ensure-box made on the gateway). For a box
with a phone block, "twilio_account_sid" and "twilio_auth_token" (its Twilio
sub-account, which twilio-box made on the gateway). Makes the
Gateway password once. The backup passphrase comes from OpenBao custody on the
gateway, for customer and internal hosts alike, so a rebuilt host reads its old
backups. A differing value already on the host is refused, never rotated,
unless this run moves backups to a new folder (see below).
Keeps every other value already in the file
(for example the OpenAI key, which a person adds). Prints one JSON line with
"changed" and the names of the keys present, never a value.
"""
import json
import os
import re
import secrets
import sys
import tempfile

path = os.path.expanduser("~/.arcforge/secrets.json")
old_path = os.path.expanduser("~/.openclaw/secrets.json")
given = json.load(sys.stdin)

data, before = None, None
for candidate in (path, old_path):
    try:
        with open(candidate) as f:
            data = json.load(f)
    except FileNotFoundError:
        continue
    # A file only at the old path is new to this path: write it here.
    before = json.dumps(data, sort_keys=True) if candidate == path else None
    break
if data is None:
    data = {}

gateway = data.setdefault("gateway", {})
gateway.setdefault("password", secrets.token_urlsafe(32))

offsite = data.setdefault("storage", {}).setdefault("offsite", {})
phrase = given.get("backup_passphrase")
if not isinstance(phrase, str) or not phrase:
    raise SystemExit("no independent backup passphrase; it must come from OpenBao custody")


def live_prefix():
    """The backup folder the host's current config writes to, or None.

    This task runs before the new config is written, so openclaw.json still
    names the folder the old passphrase encrypted."""
    try:
        with open(os.path.expanduser("~/.openclaw/openclaw.json")) as f:
            prefix = json.load(f)["storage"]["locations"]["offsite"]["settings"]["prefix"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return prefix if isinstance(prefix, str) and prefix else None


# A host made its own passphrase before custody existed (customer hosts before
# 11 Nov 2026). The custody passphrase may replace it only when this run also
# moves backups to a new folder (backup_prefix, customers/README.md): the old
# folder keeps its marker and objects, and the new folder starts clean. This
# holds on a retry after an interrupted run, because the old config stays
# until the run gets past this task.
if "passphrase" in offsite and offsite["passphrase"] != phrase:
    target, old = given.get("backup_prefix"), live_prefix()
    if not (isinstance(target, str) and target and old and old != target):
        raise SystemExit("target backup passphrase differs from independent custody; refusing rotation")
offsite["passphrase"] = phrase
offsite["accessKeyId"] = given["r2_access_key_id"]
offsite["secretAccessKey"] = given["r2_secret_access_key"]

# The box's ClawRouter key (stock clawrouter plugin, models.providers.clawrouter
# apiKey SecretRef /clawrouter/apiKey). The gateway's file is the source: a
# rotated key replaces the old one. No key given keeps what is there.
router_key = given.get("clawrouter_api_key")
if router_key is not None:
    if not isinstance(router_key, str) or not router_key.strip() or router_key != router_key.strip():
        raise SystemExit("the ClawRouter key is not one plain line")
    data.setdefault("clawrouter", {})["apiKey"] = router_key

# The box's Twilio sub-account auth token (stock voice-call plugin,
# twilio.authToken SecretRef /voiceCall/twilioAuthToken). The account SID is an
# identifier, not a secret: the config takes it from the role's own input.
twilio_sid, twilio_token = given.get("twilio_account_sid"), given.get("twilio_auth_token")
if (twilio_sid is None) != (twilio_token is None):
    raise SystemExit("the Twilio account SID and auth token come together")
if twilio_token is not None:
    if not (isinstance(twilio_sid, str) and len(twilio_sid) == 34 and twilio_sid.startswith("AC") and twilio_sid[2:].isalnum()):
        raise SystemExit("the Twilio account SID is not valid")
    if not (isinstance(twilio_token, str) and len(twilio_token) == 32 and twilio_token.isalnum()):
        raise SystemExit("the Twilio auth token is not valid")
    data.setdefault("voiceCall", {})["twilioAuthToken"] = twilio_token

connector_id, connector_secret = given.get("connector_client_id"), given.get("connector_client_secret")
if (connector_id is None) != (connector_secret is None):
    raise SystemExit("the connector client ID and secret come together")
if connector_secret is not None:
    if not (isinstance(connector_id, str) and re.fullmatch(r"[a-zA-Z0-9_-]{8,128}\.access", connector_id)
            and isinstance(connector_secret, str) and re.fullmatch(r"[a-zA-Z0-9_+/=-]{24,256}", connector_secret)):
        raise SystemExit("the connector credential has an invalid shape")
    data.setdefault("connector", {})["clientSecret"] = connector_secret

changed = json.dumps(data, sort_keys=True) != before
if changed:
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    os.chmod(os.path.dirname(path), 0o700)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".secrets.")
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
os.chmod(path, 0o600)

print(json.dumps({
    "changed": changed,
    "openai_key": bool(data.get("memory", {}).get("openaiKey")),
    "clawrouter_key": bool(data.get("clawrouter", {}).get("apiKey")),
    "twilio_token": bool(data.get("voiceCall", {}).get("twilioAuthToken")),
}))
