"""Merge provider secrets into ~/.openclaw/secrets.json, mode 0600.

Reads a JSON object on stdin: {"tunnel_token", "r2_access_key_id",
"r2_secret_access_key"}. Makes the Gateway password once. Internal hosts
receive backup_passphrase from independent controller custody; a differing
target value is refused. Customer hosts get no backup passphrase here: the
customer holds it and puts it in the stock secret store (Settings -> Secrets),
so a rebuilt host can read the old backups again. A value that an older run
left in the file is kept, never removed.
Keeps every other value already in the file
(for example the OpenAI key, which a person adds). Prints one JSON line with
"changed" and the names of the keys present, never a value.
"""
import json
import os
import secrets
import sys
import tempfile

path = os.path.expanduser("~/.openclaw/secrets.json")
given = json.load(sys.stdin)

try:
    with open(path) as f:
        data = json.load(f)
except FileNotFoundError:
    data = {}
before = json.dumps(data, sort_keys=True)

gateway = data.setdefault("gateway", {})
gateway.setdefault("password", secrets.token_urlsafe(32))

offsite = data.setdefault("storage", {}).setdefault("offsite", {})
if "backup_passphrase" in given:
    phrase = given["backup_passphrase"]
    if not isinstance(phrase, str) or not phrase:
        raise SystemExit("invalid independent backup passphrase")
    if "passphrase" in offsite and offsite["passphrase"] != phrase:
        raise SystemExit("target backup passphrase differs from independent custody; refusing rotation")
    offsite["passphrase"] = phrase
offsite["accessKeyId"] = given["r2_access_key_id"]
offsite["secretAccessKey"] = given["r2_secret_access_key"]

changed = json.dumps(data, sort_keys=True) != before
if changed:
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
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
}))
