"""Attended #2059 sender inventory. Fixed transport, no OpenBao API or credential reads."""
from concurrent.futures import ThreadPoolExecutor
import secrets
import shlex
import threading
import subprocess
import time

NODES = tuple("prod-forge-openbao" + suffix for suffix in ("", "-2", "-3", "-4", "-5"))
KINDS = {"absent", "directory", "regular", "symlink", "other"}


def require(ok):
    if not ok:
        raise ValueError("sender evidence incomplete")


def exchange(node, program, phase, data):
    require(node in NODES and phase in ("launch", "after"))
    # No SSH connection sharing. The existing host aliases pin each deployment key and host.
    argv = ["/usr/bin/ssh", "-T", "-oBatchMode=yes", "-oIdentitiesOnly=yes",
            "-oStrictHostKeyChecking=yes", "-oUpdateHostKeys=no", "-oConnectionAttempts=1",
            "-oUserKnownHostsFile=/root/.ssh/known_hosts", "-oGlobalKnownHostsFile=/dev/null",
            "-oForwardAgent=no", "-oClearAllForwardings=yes", "-oControlMaster=no",
            "-oControlPath=none", "-oConnectTimeout=6", "root@" + node,
            shlex.join(["/usr/bin/python3", "-IB", "-c", program, phase])]
    return subprocess.run(argv, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          timeout=32, check=True, env={"PATH": "/usr/bin:/bin", "HOME": "/root",
                                                       "LANG": "C.UTF-8"}).stdout


def inspect(host, doc, row, started=None):
    require(row["node"] == doc["node"] and row["unit"] == host.UNIT)
    require(row["launch"] == host.digest(host.line(doc)))
    state = row["host"]
    require(set(state) == {"target", "ledger", "active_state", "invocation_sha256"})
    require(state["active_state"] == "active" and host.hexstr(state["invocation_sha256"], 64))
    require(state["target"] in KINDS and state["ledger"] in KINDS)
    require(type(row["at_ns"]) is int)
    if started is None:
        require(set(row) == set("kind node launch boot invocation pid ticks unit at_ns host".split()))
        require(row["kind"] == "sender-start-v1" and host.hexstr(row["boot"], 64))
        require(host.hexstr(row["invocation"], 32))
        require(type(row["pid"]) is int and 1 < row["pid"] < 10**9)
        require(type(row["ticks"]) is int and row["ticks"] > 0)
        require(doc["start_ns"] <= row["at_ns"] < doc["end_ns"])
    else:
        require(set(row) == set("kind node launch started unit at_ns host".split()))
        require(row["kind"] == "sender-absent-v1" and row["at_ns"] >= started["at_ns"])
        require(row["started"] == host.digest(host.line(started)) and state == started["host"])


def collect(host, program, docs, retain, *, saved):
    # Only the journal owner writes. Serialize the whole atomic replacement,
    # including the read of the previous records, across all five workers.
    lock = threading.Lock()
    failed = threading.Event()

    def save(row):
        with lock:
            try:
                retain(row)
            except Exception:
                # Still check retirement over the second connection.
                failed.set()

    def probe(node):
        doc = docs[node]
        validated = None
        try:
            if saved is None:
                raw = exchange(node, program, "launch", host.line(dict(document=doc)))
                started = host.record(raw)
            else:
                started = saved[node]
            inspect(host, doc, started)
            validated = started
            if saved is None:
                save(started)
            raw = exchange(node, program, "after", host.line(dict(document=doc, started=started)))
            after = host.record(raw)
            inspect(host, doc, after, started)
            save(after)
            return dict(node=node, start=started, after=after, state="removed")
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
            return dict(node=node, state="unconfirmed", start=validated, launch=host.digest(host.line(doc)))

    with ThreadPoolExecutor(max_workers=5) as pool:
        reports = list(pool.map(probe, NODES))
    ok = not failed.is_set() and all(row["state"] == "removed" for row in reports)
    if ok:
        ok = all(len({row["start"][k] for row in reports}) == len(NODES)
                 for k in ("boot", "invocation", "launch"))
    retain(dict(kind="sender-inventory-v1", complete=ok, reports=reports))
    for row in reports:
        print(row["node"], "sender", row["state"])
        if row["state"] == "removed":
            state = row["after"]["host"]
            print("observer", state["target"], "ledger", state["ledger"], "OpenBao active, unchanged invocation")
    return 0 if ok else 1


def run(host, program, sha, retain):
    require(host.NODES == NODES and host.hexstr(sha, 40))
    start = time.time_ns() - 2_000_000_000
    attempt = secrets.token_hex(32)
    docs = {n: dict(issue=2059, node=n, source=sha, program=host.PROGRAM, attempt=attempt,
                    challenge=secrets.token_hex(32), start_ns=start, end_ns=start+60_000_000_000)
            for n in NODES}
    require(len({d["challenge"] for d in docs.values()} | {attempt}) == 6)
    retain(dict(kind="sender-order-v1", documents=docs))
    return collect(host, program, docs, retain, saved=None)


def reconcile(host, program, sha, retain, rows):
    # There is deliberately no launch fallback for a missing start.
    require(rows and rows[0]["event"] == "start" and rows[0]["operation"] == "sender-2059")
    require(all(r["job"] == rows[0]["job"] and r["source"] == sha
                and r["journal"] == "sender-2059-once" for r in rows))
    require(all(r["event"] == "report" for r in rows[1:]))
    records = [r["report"] for r in rows[1:]]
    orders = [r for r in records if r["kind"] == "sender-order-v1"]
    require(len(orders) == 1)
    docs = orders[0]["documents"]
    require(set(docs) == set(NODES))
    require(all(docs[n]["node"] == n and docs[n]["source"] == sha
                and docs[n]["program"] == host.PROGRAM for n in NODES))
    starts = [r for r in records if r["kind"] == "sender-start-v1"]
    saved = {r["node"]: r for r in starts}
    require(len(saved) == len(starts) and set(saved) <= set(NODES))
    return collect(host, program, docs, retain, saved=saved)
