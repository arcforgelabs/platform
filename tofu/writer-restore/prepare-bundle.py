"""Write one private, non-secret source payload. No upload or signing."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent


def payload():
    source = HERE.parent.parent / "scripts/runner-canary"
    files = re.findall(r'^    "([a-z_./-]+)",$', (HERE / "bundle.tf").read_text(), re.M)
    if not files or len(set(files)) != len(files):
        raise ValueError("Invalid bundle list")
    data_files = {"openbao/" + f for f in ("oidc-role.json", "approver.hcl", "requester.hcl.tmpl")}
    inputs = {}
    for name in files:
        path = source / name
        if ((name not in data_files and not re.fullmatch(r"[a-z_]+[.]py", name))
                or path.resolve() != path):
            raise ValueError("Unexpected path")
        inputs[name] = path.read_bytes().decode("utf-8")
    text = json.dumps(inputs, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    for char in "<>&\u2028\u2029":
        text = text.replace(char, "\\u%04x" % ord(char))
    return text.encode()


if __name__ == "__main__":
    os.umask(0o077)
    body = payload()
    digest = hashlib.sha256(body).hexdigest()
    dest = Path(sys.argv[1])
    if dest.stat().st_mode & 0o077 or dest.stat().st_uid != os.geteuid():
        raise PermissionError("Use a private directory")
    with (dest / (digest + ".json")).open("xb") as stream:
        stream.write(body)
    print(digest)
