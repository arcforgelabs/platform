#!/usr/bin/env python3
"""#1216 outage repair on a real five-voter OpenBao Raft cluster.

Disposable local servers only: a dev transit server and five Raft voters
named like production. Main is first initialised alone at one cluster
address, then restarted with another, so its stored address is wrong (#1168).
A secret is written and a stray root token made. Then:

1. raft-recover.sh refuses while a node is active, and changes nothing.
2. With the cluster down (only main runs, as a standby with no leader),
   raft-recover.sh stops the voters, keeps a copy of each Raft folder,
   writes peers.json and starts them again. The test checks five voters at
   their wanted addresses, one active node, the secret still readable, each
   copy kept and no peers.json left.
3. staff-setup.sh --revoke-stray-root, with the real recovery key, revokes
   the stray root token and its own; an auditor then finds no root token.

No secret may reach the output of either script.
"""
import re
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
# Five voters, as production after #1217 (OPENBAO_NODES in lib.sh).
NODES = ["prod-forge-openbao"] + [f"prod-forge-openbao-{i}" for i in range(2, 6)]
IPS = {n: f"127.0.0.{21 + i}" for i, n in enumerate(NODES)}


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    assert BAO, "Install the checksum-pinned bao before this proof"
    with tempfile.TemporaryDirectory(prefix="raft-recover-proof-") as directory:
        work = Path(directory)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("BAO_", "VAULT_"))}
        env.update(HOME=str(work), NO_PROXY="*", no_proxy="*")
        transit_proc = None

        def call(argv, data=None, extra=None, timeout=30):
            return subprocess.run(argv, input=data, text=True, capture_output=True, timeout=timeout,
                                  env={**env, **(extra or {})})

        def checked(argv, data=None, extra=None):
            result = call(argv, data, extra)
            assert result.returncode == 0, f"fixture {argv[:3]} failed: {result.stderr[-400:]}"
            return result.stdout

        def wait(fn, what, tries=300):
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
        cluster_ip = {n: IPS[n] for n in NODES}

        log = (work / "transit.log").open("w")
        transit_proc = subprocess.Popen([BAO, "server", "-dev", "-dev-root-token-id=transit-root",
                                         f"-dev-listen-address=127.0.0.1:{transit}"], env=env, stdout=log, stderr=log)
        t_env = {"BAO_ADDR": f"http://127.0.0.1:{transit}", "BAO_TOKEN": "transit-root"}
        wait(lambda: call([BAO, "status"], extra=t_env).returncode == 0, "transit server")
        checked([BAO, "secrets", "enable", "transit"], extra=t_env)
        checked([BAO, "write", "-f", "transit/keys/autounseal"], extra=t_env)

        def write_config(node):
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
            (work / (node + ".hcl")).write_text(f'''disable_mlock = true
api_addr     = "{addr[node]}"
cluster_addr = "https://{cluster_ip[node]}:{clu[node]}"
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

        # One stand-in systemctl for all five "hosts": the node comes from
        # OPENBAO_RECOVER_NODE, which raft-recover.sh sets in local mode.
        ctl = work / "ctl.py"
        ctl.write_text(f'''import os, signal, subprocess, sys, time
work, bao = {str(work)!r}, {BAO!r}
action, node = sys.argv[1], os.environ["OPENBAO_RECOVER_NODE"]
pidfile = os.path.join(work, node + ".pid")
def alive():
    try:
        os.kill(int(open(pidfile).read()), 0)
        return True
    except (OSError, ValueError):
        return False
if action == "is-active":
    sys.exit(0 if alive() else 3)
if action == "stop":
    if alive():
        pid = int(open(pidfile).read())
        os.kill(pid, signal.SIGTERM)
        for _ in range(300):
            if not alive():
                break
            time.sleep(0.1)
    sys.exit(0)
if action == "start":
    out = open(os.path.join(work, node + ".log"), "a")
    p = subprocess.Popen([bao, "server", "-config=" + os.path.join(work, node + ".hcl")],
                         stdout=out, stderr=out, start_new_session=True)
    open(pidfile, "w").write(str(p.pid))
    sys.exit(0)
sys.exit(9)
''')
        bin_dir = work / "bin"
        bin_dir.mkdir()
        (bin_dir / "systemctl").write_text(
            f'#!/bin/sh\n[ "$1" = is-active ] && shift\n'
            f'for a; do case "$a" in --*) ;; openbao) unit=ok ;; *) act="$a" ;; esac; done\n'
            f'[ "$unit" = ok ] || exit 9\nexec python3 {ctl} "${{act:-is-active}}"\n')
        (bin_dir / "systemctl").chmod(0o755)
        path_env = {"PATH": f"{bin_dir}:{env['PATH']}"}

        def ctl_run(action, node):
            subprocess.run(["python3", str(ctl), action], env={**env, "OPENBAO_RECOVER_NODE": node}, check=True)

        def start(node):
            (work / node).mkdir(exist_ok=True)
            write_config(node)
            ctl_run("start", node)

        def unsealed(node):
            r = call([BAO, "status", "-format=json"], extra={"BAO_ADDR": addr[node]})
            return r.returncode == 0 and not json.loads(r.stdout)["sealed"]

        def health(node):
            r = call(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", addr[node] + "/v1/sys/health"])
            return r.stdout.strip()

        try:
            # Main alone first, at 127.0.0.1, as in production.
            cluster_ip[NODES[0]] = "127.0.0.1"
            start(NODES[0])
            wait(lambda: call([BAO, "status"], extra={"BAO_ADDR": addr[NODES[0]]}).returncode in (0, 2), "main up")
            init = json.loads(checked([BAO, "operator", "init", "-recovery-shares=1", "-recovery-threshold=1",
                                       "-format=json"], extra={"BAO_ADDR": addr[NODES[0]]}))
            recovery_key, root = init["recovery_keys_b64"][0], init["root_token"]
            wait(lambda: unsealed(NODES[0]), "main unsealed")
            for node in NODES[1:]:
                start(node)

            def peers(token, via):
                r = call([BAO, "operator", "raft", "list-peers", "-format=json"],
                         extra={"BAO_ADDR": addr[via], "BAO_TOKEN": token})
                return json.loads(r.stdout)["data"]["config"]["servers"] if r.returncode == 0 else []
            wait(lambda: len(peers(root, NODES[0])) == len(NODES) and all(p["voter"] for p in peers(root, NODES[0])),
                 "five voters", 600)
            # Restart main with its new cluster_addr: the stored address stays (#1168).
            ctl_run("stop", NODES[0])
            cluster_ip[NODES[0]] = IPS[NODES[0]]
            start(NODES[0])
            wait(lambda: unsealed(NODES[0]), "main unsealed after restart")
            assert {p["node_id"]: p["address"] for p in peers(root, NODES[0])}[NODES[0]] == f"127.0.0.1:{clu[NODES[0]]}"

            admin = {"BAO_ADDR": addr[NODES[0]], "BAO_TOKEN": root}
            checked([BAO, "secrets", "enable", "-path=proof", "kv"], extra=admin)
            # A standby learns a new mount a moment later: retry the first write.
            wait(lambda: call([BAO, "write", "proof/one", "value=kept-through-recovery"], extra=admin).returncode == 0,
                 "first write to the new mount")
            (work / "audit.hcl").write_text('path "auth/token/accessors" { capabilities = ["list", "sudo"] }\n'
                                            'path "auth/token/lookup-accessor" { capabilities = ["update"] }\n'
                                            'path "proof/*" { capabilities = ["read"] }\n')
            checked([BAO, "policy", "write", "token-audit", str(work / "audit.hcl")], extra=admin)
            auditor = checked([BAO, "token", "create", "-orphan", "-policy=token-audit", "-field=token"], extra=admin).strip()
            (work / "read.hcl").write_text('path "sys/storage/raft/configuration" { capabilities = ["read", "sudo"] }\n')
            checked([BAO, "policy", "write", "raft-read", str(work / "read.hcl")], extra=admin)
            reader = checked([BAO, "token", "create", "-orphan", "-policy=raft-read", "-field=token"], extra=admin).strip()
            # The stray root token: valid, and nobody will use it again.
            stray = checked([BAO, "token", "create", "-orphan", "-policy=root", "-field=token"], extra=admin).strip()
            checked([BAO, "token", "revoke", "-self"], extra=admin)

            run_env = {
                **path_env,
                "BAO_TOKEN": reader,
                "OPENBAO_RECOVER_PEERS": " ".join(f"{n}={addr[n]}" for n in NODES),
                "OPENBAO_RECOVER_ADDRS": " ".join(f"{n}={IPS[n]}:{clu[n]}" for n in NODES),
                "OPENBAO_RECOVER_UNSEAL": f"http://127.0.0.1:{transit}",
                "OPENBAO_RECOVER_DATA": str(work / "%n"),
                "OPENBAO_RECOVER_SSH": "",
                "OPENBAO_NODES": " ".join(NODES),
                "OPENBAO_RECOVER_WAIT": "120",
            }
            recover = ["bash", str(SOURCE / "scripts/openbao/raft-recover.sh")]
            secrets = (recovery_key, root, reader, auditor, stray)

            # 1. A healthy cluster: refuse, change nothing.
            refused = call(recover, extra=run_env, timeout=60)
            assert refused.returncode != 0 and "is ACTIVE" in refused.stderr, refused.stdout + refused.stderr
            assert all(health(n) in ("200", "429") for n in NODES), "the refusal stopped a voter"
            assert not list(work.glob("*.pre-recover-*")), "the refusal made a copy"

            # 2. No leader: only main runs, as a standby.
            for n in NODES:
                ctl_run("stop", n)
            ctl_run("start", NODES[0])
            wait(lambda: health(NODES[0]) == "429", "main up as a standby with no leader")
            result = call(recover, extra=run_env, timeout=600)
            text = result.stdout + result.stderr
            assert result.returncode == 0, text[-3000:]
            for s in secrets:
                assert s not in text, "a secret reached the output"
            assert f"recovered: {len(NODES)} voters, each at its tailnet name" in text, text
            after = {p["node_id"]: (p["address"], p["voter"]) for p in peers(reader, NODES[1])}
            assert after == {n: (f"{IPS[n]}:{clu[n]}", True) for n in NODES}, after
            assert sum(health(n) == "200" for n in NODES) == 1, [health(n) for n in NODES]
            got = json.loads(checked([BAO, "read", "-format=json", "proof/one"],
                                     extra={"BAO_ADDR": addr[NODES[1]], "BAO_TOKEN": auditor}))
            assert got["data"]["value"] == "kept-through-recovery", got
            for n in NODES:
                copies = list(work.glob(n + ".pre-recover-*"))
                assert len(copies) == 1 and (copies[0] / "raft" / "raft.db").is_file(), (n, copies)
                assert not (work / n / "raft" / "peers.json").exists(), n + " kept peers.json"

            # 3. Revoke the stray root token with the real recovery key.
            active = next(n for n in NODES if health(n) == "200")
            setup_env = {**path_env, "BAO_ADDR": addr[active],
                         "OPENBAO_RECOVERY_ADDR": f"http://127.0.0.1:{recovery}", "OPENBAO_RECOVERY_SSH": ""}
            setup = ["bash", str(SOURCE / "scripts/openbao/staff-setup.sh"), "--revoke-stray-root"]
            revoked = call(setup, recovery_key + "\n", setup_env, timeout=120)
            text = revoked.stdout + revoked.stderr
            assert revoked.returncode == 0, text[-2000:]
            for s in secrets:
                assert s not in text, "a secret reached the output"
            assert "stray root tokens revoked: 1" in text, text
            assert re.search(r"revoked a stray root token: \S+ issued 20\d\d-\d\d-\d\dT", text), text
            assert "root token revoked; stray root cleanup completed" in text, text
            assert call([BAO, "token", "lookup"], extra={"BAO_ADDR": addr[active], "BAO_TOKEN": stray}).returncode != 0
            listed = json.loads(checked([BAO, "list", "-format=json", "auth/token/accessors"],
                                        extra={"BAO_ADDR": addr[active], "BAO_TOKEN": auditor}))
            for accessor in listed:
                info = json.loads(checked([BAO, "token", "lookup", "-format=json", "-accessor", accessor],
                                          extra={"BAO_ADDR": addr[active], "BAO_TOKEN": auditor}))
                assert "root" not in info["data"]["policies"], "a root token is still valid"
            print("ok: refused while active; recovered a leaderless cluster to the wanted addresses with data and copies kept; stray root revoked")
        finally:
            for n in NODES:
                try:
                    ctl_run("stop", n)
                except Exception:
                    pass
            if transit_proc is not None and transit_proc.poll() is None:
                transit_proc.terminate()
                transit_proc.wait(timeout=30)
            log.close()


if __name__ == "__main__":
    main()
