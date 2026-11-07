#!/usr/bin/env bash
# List processes with secret-looking argument values masked, for operators and agents who must
# read a host's command lines without copying a credential into a terminal, log or transcript
# (arcforgelabs/infrastructure#388). Never print raw `ps -o args`, /proc/<pid>/cmdline or
# /proc/<pid>/environ from a host; use this instead. Run as root to see every process.
#   ssh <host> 'sudo -n bash -s -- [pattern]' < scripts/secrets/ps-redacted.sh
# With a pattern, only command lines matching it (Python regex, case-insensitive) are shown.
set -euo pipefail
exec python3 -I - "${1:-}" <<'PY'
import os, pwd, re, shlex, sys
pattern = re.compile(sys.argv[1], re.I) if len(sys.argv) > 1 and sys.argv[1] else None
SECRET = r"(token|secret|passw|api[-_]?key|auth|credential|private[-_]?key|cookie|bearer)"
FLAG_VALUE = re.compile(r"^(-{1,2}[\w.-]*" + SECRET + r"[\w.-]*=).*$", re.I)
FLAG = re.compile(r"^-{1,2}[\w.-]*" + SECRET + r"[\w.-]*$", re.I)
PATH_FLAG = re.compile(r"-(file|path|dir|env)$", re.I)
QUERY = re.compile(r"([?&](?:token|key|secret|sig|signature|auth)=)[^&\s]+", re.I)
USERINFO = re.compile(r"://[^/:@\s]+:[^/@\s]+@")
HEADER = re.compile(r"^([\w-]*" + SECRET + r"[\w-]*:)(?:\s*.*)$", re.I)
ENV_ASSIGN = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*" + SECRET + r"[A-Za-z0-9_]*=).*$", re.I)

def redact(args):
    out, mask = [], False
    for a in args:
        if not mask and HEADER.match(a):
            out.append(HEADER.sub(r"\1 <redacted>", a)); continue
        if not mask and len(a.split()) > 1:
            # A script string (`bash -c '…'`): mask the words inside it the same way.
            try:
                words = shlex.split(a)
            except ValueError:
                out.append("<redacted>"); continue
            out.append(" ".join(redact(words))); continue
        if mask:
            out.append("<redacted>"); mask = False; continue
        if FLAG_VALUE.match(a):
            a = FLAG_VALUE.sub(r"\1<redacted>", a)
        elif FLAG.match(a) and not PATH_FLAG.search(a):
            mask = True
        elif a.lower() == "bearer":
            mask = True
        elif ENV_ASSIGN.match(a):
            a = ENV_ASSIGN.sub(r"\1<redacted>", a)
        a = QUERY.sub(r"\1<redacted>", a)
        a = USERINFO.sub("://<redacted>@", a)
        out.append(a)
    return out

me = os.getpid()
for pid in sorted((int(p) for p in os.listdir("/proc") if p.isdigit())):
    if pid == me:
        continue
    try:
        raw = open(f"/proc/{pid}/cmdline", "rb").read()
        uid = os.stat(f"/proc/{pid}").st_uid
        ppid = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[1]
    except OSError:
        continue
    args = [a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]
    if not args:
        continue
    line = " ".join(redact(args))
    if pattern and not pattern.search(line):
        continue
    try:
        user = pwd.getpwuid(uid).pw_name
    except KeyError:
        user = str(uid)
    print(f"{pid} {ppid} {user} {line}")
PY
