"""Retire only the temporary logins and ACLs from a single first grant."""
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import time

from first_install import temporary_name
from install_service import api, record, require
from supervised_install import (ACL, JOURNAL, STAFF, QUALIFIED_VERSION, canonical, digest,
                                objects, validate, verify)


def cleanup_rule(plan):
    name = temporary_name("runner-first-retire", plan["run"])
    acl = ""
    for path in [*objects(plan), ACL + name]:
        acl += 'path "' + path + '" { capabilities = ["read", "delete"] }\n'
    acl += 'path "' + STAFF + '/role" { capabilities = ["list"] }\n'
    acl += 'path "' + STAFF + '/config" { capabilities = ["read"] }\n'
    acl += 'path "sys/' + STAFF + '" { capabilities = ["read", "delete", "sudo"] }\n'
    return name, {"policy": acl, "cas": 0}


def retire(plan, request, journal, changes, rule):
    """Never delete a changed object, another login or a final pilot policy."""
    name, payload = rule
    mount = "sys/" + STAFF
    removed = []
    uncertain = []

    def owned(data):
        evidence = json.loads((journal / "mount").read_bytes())
        require(evidence["plan_sha256"] == digest(plan) and evidence["sha256"] == digest(data))
        code, config = request("GET", STAFF + "/config", None)
        require(code == 200 and digest(config["data"]) == json.loads((journal / "reserved").read_bytes())["staff_sha256"])

    def health():
        status, data = request("GET", "sys/health", None)
        require(status == 200 and data["cluster_id"] == plan["cluster"] and data["version"] == QUALIFIED_VERSION
                and data["initialized"] is True and data["sealed"] is False and data["standby"] is False)

    def remove(path, expected):
        health()
        status, result = request("GET", path, None)
        if status == 404 and result == {"errors": []} and path != ACL + name:
            return
        require(status == 200)
        if path == mount:
            owned(result["data"])
        else:
            verify(path, expected, result["data"])
        status, result = request("DELETE", path, None)
        require(status == 204 and result is None)
        removed.append(path)
        if path not in (mount, ACL + name):
            status, result = request("GET", path, None)
            require(status == 404 and result == {"errors": []})

    def retire_mount():
        health()
        code, result = request("GET", mount, None)
        if code == 400 and result == {"errors": ["No auth engine at jwt-runner-first/"]}:
            return
        require(code == 200)
        owned(result["data"])
        for path in changes:
            if path.startswith(STAFF + "/"):
                remove(path, changes[path])
        code, result = request("LIST", STAFF + "/role", None)
        require(code == 404 and result == {"errors": []})
        remove(mount, None)
        code, result = request("GET", mount, None)
        require(code == 400 and result == {"errors": ["No auth engine at jwt-runner-first/"]})

    try:
        retire_mount()
    except Exception:
        uncertain.append(mount)
    ordered = [p for p in changes if not p.startswith((ACL, STAFF + "/"))]
    ordered += [p for p in changes if p.startswith(ACL)]
    for path in ordered + [ACL + name]:
        try:
            remove(path, payload if path == ACL + name else changes[path])
            if path == ACL + name:
                status, _ = request("GET", path, None)
                require(status == 403)
        except Exception:
            uncertain.append(path)
    record(journal, "reconcile" if uncertain else "retired",
           dict(plan_sha256=digest(plan), removed=removed, uncertain=uncertain))
    require(not uncertain)


def provision(plan, request):
    name, payload = cleanup_rule(plan)
    path = ACL + name
    code, data = request("GET", path, None)
    require(code == 404 and data == {"errors": []})
    code, data = request("POST", path, payload)
    require(code == 204 and data is None)
    code, data = request("GET", path, None)
    require(code == 200)
    verify(path, payload, data["data"])
    code, data = request("POST", "auth/token/create-orphan",
                         dict(type="batch", policies=[name], no_default_policy=True, renewable=False, ttl=420))
    require(code == 200)
    auth = data["auth"]
    require(auth["policies"] == auth["token_policies"] == [name] and not auth.get("identity_policies")
            and auth["orphan"] is True and auth["renewable"] is False
            and auth["token_type"] == "batch" and auth["lease_duration"] == 420)
    return auth["client_token"]


def arm(plan, request, journal):
    """Wait for independent custody before creating any login. No owner credential leaves the parent."""
    require(journal == JOURNAL / "changes")
    command = ["/usr/bin/systemd-run", "--quiet", "--pipe", "--wait", "--collect", "--service-type=exec",
               "--unit=platform-runner-first-retire", "--property=RuntimeMaxSec=410s", "--property=LimitCORE=0",
               "--property=NoNewPrivileges=yes", "--property=UMask=0077",
               "/usr/bin/python3", "-I", "-B", "-c",
               'import sys; sys.path.insert(0,sys.argv[1]); import supervised_cleanup; supervised_cleanup.wait()',
               str(Path(__file__).resolve().parent)]
    process = subprocess.Popen(command, env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               start_new_session=True, bufsize=0)
    with process.stdin as stream:
        token = provision(plan, request)
        packet = canonical([plan, token])
        require(len(packet) < 8192 and stream.write(packet) == len(packet))
    with process.stdout as ready:
        require(select.select([ready], [], [], 10)[0] and ready.read(1) == b"1")
    require((journal / "armed").is_file())


def wait():
    plan, token = json.loads(sys.stdin.buffer.read(8192))
    journal = JOURNAL / "changes"
    receipt = json.loads((journal / "reserved").read_bytes())
    validate(plan, receipt["source"], receipt["plan_sha256"])
    changes = objects(plan)
    require(digest(changes) == receipt["objects_sha256"])
    name, payload = cleanup_rule(plan)

    def request(method, path, body):
        return api(1, method, path, None if path == "sys/health" else token, body)

    code, result = request("GET", ACL + name, None)
    require(code == 200)
    verify(ACL + name, payload, result["data"])
    record(journal, "armed", dict(plan_sha256=digest(plan)))
    try:
        os.write(1, b"1")
    except BrokenPipeError:
        pass
    time.sleep(max(0, min(310, plan["end"] - time.time() + 10)))
    retire(plan, request, journal, changes, (name, payload))
