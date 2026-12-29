"""Temporary Samuel-only UI cut. No CLI or configurable destinations."""
import json
import re
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, build_opener

MAIN = "prod-forge-openbao"
NAMES = [MAIN] + [MAIN + "-" + str(i) for i in range(2, 6)]
URLS = ["https://" + n + ".tail652898.ts.net:8200" for n in NAMES]


class Direct(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def require(ok):
    if not ok:
        raise ValueError("OpenBao UI check failed")


def cluster(enabled):
    client = build_opener(Direct)
    leaders, ids = [], set()
    for url in URLS:
        with client.open(url + "/v1/sys/health?standbyok=true", timeout=5) as r:
            data = json.load(r)
        require(data["initialized"] is True and data["sealed"] is False
                and data["version"] == "2.7.4" and type(data["standby"]) is bool)
        ids.add(data["cluster_id"])
        if not data["standby"]:
            leaders.append(url)
        expected = enabled and url == URLS[0]
        try:
            with client.open(url + "/ui/", timeout=5) as r:
                require(expected and r.status == 200 and r.headers.get_content_type() == "text/html"
                        and b"<script" in r.read(262144))
        except HTTPError as error:
            require(not expected and error.code == 404)
    require(len(ids) == 1 and all(ids) and len(leaders) == 1 and leaders[0] != URLS[0])
    return ids.pop(), leaders[0]


def preview(output):
    recap = re.findall(rb"^([\w-]+)\s+: ok=\d+\s+changed=(\d+)\s+unreachable=0\s+failed=0\s+skipped=\d+\s+rescued=0\s+ignored=0\s*$", output, re.M)
    require(sorted(recap) == sorted((n.encode(), b"2" if n == MAIN else b"0")
                                    for n in ["localhost", *NAMES]))
    changed = []
    task = None
    for line in output.splitlines():
        header = re.match(rb"^(?:TASK|RUNNING HANDLER) \[(.*)\] ", line)
        if header:
            task = header[1]
        if line.startswith(b"changed:"):
            require(line.rstrip() == b"changed: [" + MAIN.encode() + b"]")
            changed.append(task)
    require(changed == [b"openbao : Write the OpenBao configuration",
                        b"openbao : Restart the OpenBao service"])
    require([s for s in output.splitlines() if s.startswith((b"+", b"-"))
             and not s.startswith((b"+++", b"---"))] == [b"-ui        = false", b"+ui        = true"])


def run(source, path, authorize):
    scripts = source / "scripts/openbao"
    env = dict(PYTHONDONTWRITEBYTECODE="1", HOME="/root", PATH=path, LANG="C.UTF-8", ANSIBLE_NOCOLOR="1",
               SOPS_AGE_KEY_FILE="/etc/arcforge/secrets/sops/platform.agekey")

    def call(stage, argv, cwd=source, payload=None, timeout=100):
        print("Checking", stage, flush=True)
        result = subprocess.run(argv, env=env, cwd=cwd, input=payload or b"",
                                capture_output=True, timeout=timeout)
        require(result.returncode == 0)
        return result.stdout

    def check():
        for step in ("raft-check", "transit-check", "snapshot-check"):
            call(step, ["/bin/bash", scripts / (step + ".sh")])
        return cluster(False)

    def healthy():
        call("five voters caught up", ["/usr/bin/python3", "-IB", scripts / "raft-health.py", *URLS])

    def remote(mode, pin):
        require(mode in ("preview", "apply", "record") and re.fullmatch("[0-9a-f]{64}", pin))
        payload = f'MODE="{mode}"\nPIN="{pin}"\n'.encode() + (scripts / "ui-standby2059.py").read_bytes()
        result = call(mode, ["/usr/bin/ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes",
                             "-oIdentitiesOnly=yes", "-oConnectTimeout=10", "-oControlPath=none",
                             "-i", "/root/.ssh/openbao-deploy", "root@" + MAIN,
                             "/usr/bin/python3 -IB -"], payload=payload, timeout=180)
        require(re.fullmatch(rb"[0-9a-f]{64}\n", result))
        return result.decode().strip()

    original = check()
    preview(call("Raft preview", ["ansible-playbook", "playbooks/openbao-raft.yml", "--check", "--diff"],
                 cwd=source / "ansible", timeout=600))
    before = remote("preview", "0" * 64)
    healthy()
    print("Five voters ready. Only main standby UI false -> true.", flush=True)
    authorize()
    require(check() == original)
    healthy()
    after = remote("apply", before)
    time.sleep(12)
    healthy()
    require(cluster(True) == original)
    require(remote("record", after) == after)
    print("Five voters healthy. Main UI served. Four other UI paths absent.", flush=True)
