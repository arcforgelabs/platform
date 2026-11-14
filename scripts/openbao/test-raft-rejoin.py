#!/usr/bin/env python3
"""#1168 on a real three-voter OpenBao Raft cluster with a transit seal.

Disposable local servers only: a dev transit server and three Raft voters
named like production. Main is first initialised with one cluster address,
then restarted with another. The test shows that a restart does not change
main's stored address (why #1168 needs a repair), then pipes the real
recovery key to `staff-setup.sh --raft-rejoin-main` and checks that main
is a voter again at its new address, its old Raft folder is kept, no root
token is left (an auditor lists every token), and nothing secret reached the
output. Main leads before the run, as in production, so the step-down and
the wait for a new ACTIVE node run too.
"""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time

SOURCE = Path(__file__).resolve().parents[2]
BAO = shutil.which("bao")
NODES = ["prod-forge-openbao", "prod-forge-openbao-2", "prod-forge-openbao-3"]
IPS = {"prod-forge-openbao": "127.0.0.21", "prod-forge-openbao-2": "127.0.0.22", "prod-forge-openbao-3": "127.0.0.23"}


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    assert BAO, "Install the checksum-pinned bao before this proof"
    with tempfile.TemporaryDirectory(prefix="raft-rejoin-proof-") as directory:
        work = Path(directory)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("BAO_", "VAULT_"))}
        env.update(HOME=str(work), NO_PROXY="*", no_proxy="*")
        procs = {}

        def call(argv, data=None, extra=None, timeout=30):
            return subprocess.run(argv, input=data, text=True, capture_output=True, timeout=timeout,
                                  env={**env, **(extra or {})})

        def checked(argv, data=None, extra=None):
            result = call(argv, data, extra)
            assert result.returncode == 0, f"fixture {argv[:3]} failed: {result.stderr[-400:]}"
            return result.stdout

        def wait(fn, what, tries=200):
            for _ in range(tries):
                if fn():
                    return
                time.sleep(0.2)
            raise AssertionError("timed out: " + what)

        transit = port()
        api = {n: port() for n in NODES}
        clu = {n: port() for n in NODES}
        recovery = port()
        addr = {n: f"http://127.0.0.1:{api[n]}" for n in NODES}

        # The transit seal server.
        log = (work / "transit.log").open("w")
        procs["transit"] = subprocess.Popen([BAO, "server", "-dev", "-dev-root-token-id=transit-root",
                                             f"-dev-listen-address=127.0.0.1:{transit}"], env=env, stdout=log, stderr=log)
        t_env = {"BAO_ADDR": f"http://127.0.0.1:{transit}", "BAO_TOKEN": "transit-root"}
        wait(lambda: call([BAO, "status"], extra=t_env).returncode == 0, "transit server")
        checked([BAO, "secrets", "enable", "transit"], extra=t_env)
        checked([BAO, "write", "-f", "transit/keys/autounseal"], extra=t_env)

        def config(node, cluster_ip):
            peers = "".join(f'''
  retry_join {{
    leader_api_addr = "{addr[p]}"
  }}''' for p in NODES if p != node)
            extra = f'''
listener "tcp" {{
  address = "127.0.0.1:{recovery}"
  tls_disable = true
  disable_unauthed_generate_root_endpoints = false
}}''' if node == NODES[0] else ""
            path = work / (node + ".hcl")
            path.write_text(f'''disable_mlock = true
api_addr     = "{addr[node]}"
cluster_addr = "https://{cluster_ip}:{clu[node]}"
storage "raft" {{
  path    = "{work / node}"
  node_id = "{node}"{peers}
}}
listener "tcp" {{
  address         = "127.0.0.1:{api[node]}"
  cluster_address = "0.0.0.0:{clu[node]}"
  tls_disable     = true
}}{extra}
seal "transit" {{
  address    = "http://127.0.0.1:{transit}"
  token      = "transit-root"
  key_name   = "autounseal"
  mount_path = "transit/"
}}
''')
            return path

        def start(node, cluster_ip):
            (work / node).mkdir(exist_ok=True)
            out = (work / (node + ".log")).open("a")
            procs[node] = subprocess.Popen([BAO, "server", "-config=" + str(config(node, cluster_ip))],
                                           env=env, stdout=out, stderr=out)
            (work / (node + ".pid")).write_text(str(procs[node].pid))

        def stop(node):
            procs[node].terminate()
            procs[node].wait(timeout=30)

        def unsealed(node):
            r = call([BAO, "status", "-format=json"], extra={"BAO_ADDR": addr[node]})
            return r.returncode == 0 and not json.loads(r.stdout)["sealed"]

        try:
            # Main alone first, at the address it had at its first init.
            start(NODES[0], "127.0.0.1")
            wait(lambda: call([BAO, "status"], extra={"BAO_ADDR": addr[NODES[0]]}).returncode in (0, 2), "main up")
            init = json.loads(checked([BAO, "operator", "init", "-recovery-shares=1", "-recovery-threshold=1",
                                       "-format=json"], extra={"BAO_ADDR": addr[NODES[0]]}))
            recovery_key, root = init["recovery_keys_b64"][0], init["root_token"]
            wait(lambda: unsealed(NODES[0]), "main unsealed")
            admin = {"BAO_ADDR": addr[NODES[0]], "BAO_TOKEN": root}
            for node in NODES[1:]:
                start(node, IPS[node])
            token = {"value": root}

            def peers(via=NODES[1]):
                r = call([BAO, "operator", "raft", "list-peers", "-format=json"],
                         extra={"BAO_ADDR": addr[via], "BAO_TOKEN": token["value"]})
                return json.loads(r.stdout)["data"]["config"]["servers"] if r.returncode == 0 else []
            wait(lambda: len(peers(NODES[0])) == 3 and all(p["voter"] for p in peers(NODES[0])), "three voters", 400)

            # Restart main with its new cluster_addr: the stored address stays (#1168).
            stop(NODES[0])
            start(NODES[0], IPS[NODES[0]])
            wait(lambda: unsealed(NODES[0]), "main unsealed after restart")
            wait(lambda: len(peers(NODES[0])) == 3, "peers after restart")
            stored = {p["node_id"]: p["address"] for p in peers(NODES[0])}
            assert stored[NODES[0]] == f"127.0.0.1:{clu[NODES[0]]}", stored

            # Main leads, as in production (it was initialised alone): step the
            # others down until it does, so the step-down path runs.
            def leader():
                return next((p["node_id"] for p in peers(NODES[0]) if p["leader"]), None)

            for _ in range(20):
                if leader() == NODES[0]:
                    break
                lead = leader()
                if lead:
                    call([BAO, "operator", "step-down"], extra={"BAO_ADDR": addr[lead], "BAO_TOKEN": root})
                time.sleep(3)
            wait(lambda: leader() == NODES[0] and json.loads(call(
                [BAO, "read", "-format=json", "sys/leader"], extra={"BAO_ADDR": addr[NODES[0]]}).stdout)["data"]["is_self"],
                "main active")

            # An auditor that can list tokens, to prove no root token is left.
            (work / "audit.hcl").write_text('path "auth/token/accessors" { capabilities = ["list", "sudo"] }\n'
                                            'path "auth/token/lookup-accessor" { capabilities = ["update"] }\n')
            checked([BAO, "policy", "write", "token-audit", str(work / "audit.hcl")], extra=admin)
            auditor = checked([BAO, "token", "create", "-orphan", "-policy=token-audit", "-field=token"], extra=admin).strip()

            # A read-only token for the preflight, like the gateway's.
            (work / "read.hcl").write_text('path "sys/storage/raft/configuration" { capabilities = ["read", "sudo"] }\n')
            checked([BAO, "policy", "write", "raft-read", str(work / "read.hcl")], extra=admin)
            reader = checked([BAO, "token", "create", "-orphan", "-policy=raft-read", "-field=token"], extra=admin).strip()
            checked([BAO, "token", "revoke", "-self"], extra=admin)
            token["value"] = reader

            # Host stand-ins for the fixed command on main: systemctl and install.
            bin_dir = work / "bin"
            bin_dir.mkdir()
            restart = work / "restart.py"
            restart.write_text(f'''import os, signal, subprocess, sys, time
node, pidfile = "{NODES[0]}", "{work / (NODES[0] + '.pid')}"
if sys.argv[1] == "stop":
    pid = int(open(pidfile).read())
    os.kill(pid, signal.SIGTERM)
    for _ in range(300):
        try:
            os.kill(pid, 0)
        except OSError:
            break
        time.sleep(0.1)
else:
    out = open("{work / (NODES[0] + '.log')}", "a")
    p = subprocess.Popen(["{BAO}", "server", "-config={work / (NODES[0] + '.hcl')}"], stdout=out, stderr=out,
                         start_new_session=True)
    open(pidfile, "w").write(str(p.pid))
''')
            (bin_dir / "systemctl").write_text(f'#!/bin/sh\n[ "$2" = openbao ] || exit 9\nexec python3 {restart} "$1"\n')
            (bin_dir / "install").write_text('#!/bin/sh\nfor last; do :; done\nmkdir -p "$last" && chmod 700 "$last"\n')
            for tool in bin_dir.iterdir():
                tool.chmod(0o755)
            procs[NODES[0]] = None  # restart.py owns main from here.

            run_env = {
                "PATH": f"{bin_dir}:{env['PATH']}",
                "BAO_TOKEN": reader,
                "OPENBAO_REJOIN_PEERS": " ".join(f"{n}={addr[n]}" for n in NODES),
                "OPENBAO_REJOIN_ADDRS": " ".join(f"{n}={IPS[n]}:{clu[n]}" for n in NODES),
                "OPENBAO_REJOIN_SUFFIX": "example.ts.net",
                "OPENBAO_REJOIN_DATA": str(work / NODES[0]),
                "OPENBAO_REJOIN_SSH": "",
                "OPENBAO_REJOIN_SKIP_SNAPSHOT": "1",
                "OPENBAO_RECOVERY_ADDR": f"http://127.0.0.1:{recovery}",
                "OPENBAO_RECOVERY_SSH": "",
            }
            setup = ["bash", str(SOURCE / "scripts/openbao/staff-setup.sh"), "--raft-rejoin-main"]
            result = call(setup, recovery_key + "\n", run_env, timeout=300)
            text = result.stdout + result.stderr
            assert result.returncode == 0, text[-2000:]
            for secret in (recovery_key, root, reader, auditor):
                assert secret not in text, "a secret reached the output"
            assert "root token revoked; main rejoined at its tailnet name (#1168)" in text, text
            after = {p["node_id"]: (p["address"], p["voter"]) for p in peers()}
            assert after == {n: (f"{IPS[n]}:{clu[n]}", True) for n in NODES}, after
            assert "main stepped down" in text, text
            listed = json.loads(checked([BAO, "list", "-format=json", "auth/token/accessors"],
                                        extra={"BAO_ADDR": addr[NODES[1]], "BAO_TOKEN": auditor}))
            for accessor in listed:
                info = json.loads(checked([BAO, "token", "lookup", "-format=json", "-accessor", accessor],
                                          extra={"BAO_ADDR": addr[NODES[1]], "BAO_TOKEN": auditor}))
                assert "root" not in info["data"]["policies"], "a root token is still valid"
            aside = [p.name for p in work.iterdir() if p.name.startswith(NODES[0] + ".pre-1168-")]
            assert len(aside) == 1 and any((work / aside[0]).iterdir()), "old Raft folder not kept"
            # A second run sees nothing to do and makes no root token.
            again = call(setup, recovery_key + "\n", run_env, timeout=60)
            assert again.returncode == 0 and "nothing to do" in again.stdout, again.stdout + again.stderr
            assert "root token made" not in again.stdout
            print("ok: restart kept 127.0.0.1; rejoin moved main to its new address; old data kept; rerun is a no-op")
        finally:
            pid_file = work / (NODES[0] + ".pid")
            if pid_file.exists():
                try:
                    os.kill(int(pid_file.read_text()), 15)
                except OSError:
                    pass
            for p in procs.values():
                if p is not None and p.poll() is None:
                    p.terminate()
                    p.wait(timeout=30)
            log.close()


if __name__ == "__main__":
    main()
