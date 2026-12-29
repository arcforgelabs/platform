"""Offline tests for the single attended restore."""
import hashlib
import io
import json
import runpy
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

FILES = Path(__file__).resolve().parents[1] / "files"
stage = runpy.run_path(str(FILES / "platform-stage-restore"))


def fixture():
    host, name = stage["HOST"], stage["BUILD"]
    instance = "b6c82748-6611-4e04-aaaa-aaaaaaaaaaaa"
    volume = "b3fa140a-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    group = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    rows = {
        "vultr_instance": dict(id=instance, hostname=host, label=host, region="syd", main_ip="192.0.2.2",
                               plan="vx1-g-2c-8g-120s", firewall_group_id=group, enable_ipv6=False),
        "vultr_block_storage": dict(id=volume, label=host+"-worktrees", region="syd",
                                    attached_to_instance=instance, size_gb=40, block_type="high_perf"),
        "vultr_firewall_group": dict(id=group),
        "vultr_firewall_rule": dict(firewall_group_id=group, protocol="icmp", ip_type="v4",
                                    subnet="192.0.2.1", subnet_size=32),
        "cloudflare_dns_record": dict(name=name, proxied=True, content="test.cfargotunnel.com"),
        "cloudflare_zero_trust_access_application": dict(domain=name, policies=[dict(id="policy")]),
        "cloudflare_zero_trust_access_policy": dict(id="policy", decision="non_identity",
            include=[dict(service_token=dict(token_id="one"))]),
        "cloudflare_zero_trust_tunnel_cloudflared": dict(id="test"),
        "cloudflare_zero_trust_tunnel_cloudflared_config": dict(tunnel_id="test", config=dict(
            ingress=[dict(hostname=name, service="ssh://localhost:2222"), dict(service="http_status:404")])),
        "random_bytes": {},
    }
    resources = [dict(mode="managed", type=k, values=v, name="staff_stage",
                      index=0 if k.startswith("vultr_firewall") else "brtnrg") for k,v in rows.items()]
    return dict(values=dict(root_module=dict(resources=resources))), rows


class Restore(unittest.TestCase):
    @patch("subprocess.Popen")
    def test_recognize_only_pinned_peer(self, popen):
        customer = Mock(ROBOFORGE_SSH_ARGS="-o StrictHostKeyChecking=yes", DEPLOY_KEY="fixture")
        meta = stage["binding"](fixture()[0])
        customer.bounded_observation.return_value = b"other"
        with self.assertRaises(ValueError):
            stage["start_peer"](customer,meta,{})
        popen.assert_not_called()
        customer.bounded_observation.return_value = (stage["HOST"]+"\n"+meta["server"]+"\n").encode()
        stage["start_peer"](customer,meta,{})
        args = popen.call_args.args[0]
        self.assertEqual(args[:-1],customer.bounded_observation.call_args.args[0][:-1])
        self.assertIn("StrictHostKeyChecking=yes",args)
        self.assertIn("arcforge@"+stage["BUILD"],args)
        self.assertNotIn("useradd", args[-1])
        compile(stage["REMOTE"],"<stage>","exec")

    def test_only_interrupted_source_qualifies_once(self):
        direct = runpy.run_path(str(FILES / "platform-role-direct"))
        approval = direct["Approval"](None, None, None, ["stage-restore","a"*40,stage["ORDER"]])
        ledger = Mock()
        approval.journal_owner = lambda: ledger
        github = Mock(return_value={"status":"ahead"})
        start = dict(event="start", job="one", journal="stage-2835-restore",
                     source="e15117157e44d5a2dc6e3344027ab0b53b38f9be", operation="stage-restore",
                     target="prod-forge-gateway")
        for records in ([], [dict(start,source="c"*40)], [dict(start,target="other")],
                        [dict(start,operation="other")], [start,dict(start,event="end")],
                        [start,dict(start,job="two",journal=stage["ORDER"])]):
            ledger.journal_entries.return_value = records
            with self.assertRaises(ValueError):
                approval.qualify(github,"example","mock")
        ledger.journal_entries.return_value = [start]
        approval.qualify(github,"example","mock")
        self.assertEqual(approval.retry_of,start["journal"])
        github.return_value = {"status":"diverged"}
        with self.assertRaises(ValueError):
            approval.qualify(github,"example","mock")
        with self.assertRaises(ValueError):
            direct["parse_request"](["stage-restore","a"*40,start["journal"]])
        for journal in (start["journal"],stage["ORDER"]):
            status = direct["Approval"](None,None,None,["status",journal])
            self.assertEqual(status.account,approval.account)

    def test_binding(self):
        state, rows = fixture()
        self.assertEqual(stage["binding"](state)["token_id"], "one")
        for kind,key,value in [("vultr_instance","id","other"), ("vultr_firewall_rule","protocol","tcp"),
                               ("vultr_block_storage","size_gb",80), ("cloudflare_dns_record","proxied",False),
                               ("cloudflare_zero_trust_access_application","policies",[])]:
            with patch.dict(rows[kind], {key:value}), self.assertRaises(ValueError):
                stage["binding"](state)
        state["values"]["root_module"]["resources"].pop()
        with self.assertRaises(ValueError):
            stage["binding"](state)

    @patch.dict("os.environ", TF_VAR_vultr_api_key="fixture")
    @patch("http.client.HTTPSConnection")
    def test_live_identity(self, client):
        state, rows = fixture()
        meta = stage["binding"](state)
        response = client.return_value.getresponse.return_value
        response.status = 200
        vm = dict(rows["vultr_instance"],power_status="running")
        disk = rows["vultr_block_storage"]
        response.read.side_effect = [json.dumps(dict(instance=vm)),json.dumps(dict(block=disk)),
                                     json.dumps(dict(instance=dict(vm, id=vm["id"][:-1]+"b")))]
        stage["verify_live"](state, meta)
        with self.assertRaises(ValueError):
            stage["verify_live"](state, meta)

    def test_wrong_job(self):
        approval = Mock(argv=["stage-restore","a"*40,"other"],sha="a"*40)
        with self.assertRaises(ValueError):
            stage["execute"](approval,None)
        approval.role.host_lock.assert_not_called()

    def test_only_destination_locked_during_upload(self):
        for fail in (False, True):
            with self.subTest(interrupted=fail):
                self.check_upload_locks(fail)

    def check_upload_locks(self, fail):
        import os
        from unittest.mock import MagicMock

        # Use the production flock implementation against a private directory.
        locks = runpy.run_path(str(FILES / "platform-role-self"))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shelf = root/"releases"/"old"
            shelf.mkdir(parents=True)
            current = root/"current"
            current.symlink_to(shelf)
            sha = "a"*40
            approval = MagicMock(shelf=shelf, sha=sha, account="samuel-direct-stage-2835",
                                 argv=["stage-restore", sha, stage["ORDER"]])
            role = approval.role
            role.TOOLS_LOCK, role.ROLE_LOCK = locks["TOOLS_LOCK"], locks["ROLE_LOCK"]
            def acquire(name, shared=False):
                return locks["host_lock"](name, shared=shared, lock_dir=folder, wait=0)
            role.host_lock.side_effect = acquire
            role.installed_source.return_value.selected.return_value = sha
            role.installed_source.return_value.snapshot.return_value = root
            approval.trusted.return_value.read_bytes.return_value = b'{"repo":"arcforgelabs/platform"}'
            job = approval.load.return_value.start.return_value.__enter__.return_value
            job.run.return_value = Mock(returncode=0, stdout=b"{}")
            approval.admitted_session.return_value = approval.session
            targets = ("customer-brtnrg", "customers@box-brtnrg")
            global_locks = (role.TOOLS_LOCK, role.ROLE_LOCK)
            events = []

            def blocked(names):
                for name in names:
                    with self.assertRaises(locks["Refused"]):
                        os.close(acquire(name))

            def ready(*args):
                blocked(targets + global_locks)
                events.append("ready")
                return b"age1" + b"a"*58

            def upload(peer, recipient):
                blocked(targets)
                # Model an unrelated host operation and a full release switch.
                os.close(acquire("customer-other"))
                for name in global_locks:
                    os.close(acquire(name))
                current.unlink()
                current.symlink_to(root/"releases"/"new")
                events.append("upload")
                if fail:
                    raise BrokenPipeError("interrupted upload")

            def finish(result):
                blocked(targets)
                events.append("receipt")

            approval.finish.side_effect = finish
            original = tempfile.TemporaryDirectory
            with patch.dict(stage["execute"].__globals__, start_peer=Mock(), receive=ready,
                            transfer=upload), patch.object(tempfile, "TemporaryDirectory",
                            side_effect=lambda **kw: original(dir=root)):
                with redirect_stdout(io.StringIO()):
                    result = stage["execute"](approval, shelf/"sbin/platform-role-direct")
            if fail:
                self.assertEqual(result, 1)
                self.assertEqual(events, ["ready", "upload"])
                approval.finish.assert_not_called()
            else:
                self.assertEqual(result, 0)
                self.assertEqual(events, ["ready", "upload", "receipt"])
                approval.finish.assert_called_once_with(0)
            for name in targets + global_locks:
                os.close(acquire(name))

    def test_sender_restarts_deadline_at_receiver_readiness(self):
        sender = runpy.run_path(str(FILES.parents[3]/"scripts/gateway/stage-file.py"))
        ssh, seal = Mock(), Mock()
        ssh.stdout = io.BytesIO(b"Ready for sealed file age1"+b"a"*58+bytes([10])
                                + b"Offline only. Counts for comparison, not permission to switch:"
                                + b" 1"*14+bytes([10]))
        ssh.wait.return_value = seal.wait.return_value = 0
        timers = [Mock(), Mock()]
        def stream(*args):
            timers[0].cancel.assert_called_once_with()
            timers[0].join.assert_called_once_with()
            timers[1].start.assert_called_once_with()
        proc = Mock()
        proc.check_output.return_value = sender["EXPECTED"].encode()
        proc.Popen.side_effect = [ssh, seal]
        with patch.dict(sender["send"].__globals__, os=Mock(name="platform"), subprocess=proc,
                        frames=stream), patch("threading.Timer", side_effect=timers) as timer, redirect_stdout(io.StringIO()):
            sender["send"].__globals__["os"].name = "nt"
            sender["send"]("a"*40)
        self.assertEqual([item.args[0] for item in timer.call_args_list], [7200, 14400])
        timers[1].cancel.assert_called_once_with()

    def test_workstation_relay(self):
        import base64
        content = b"age-encryption.org/v1\n" + b"x"*110000
        frame = base64.b64encode(content)
        src, dst = io.BytesIO(frame), io.BytesIO()
        stage["relay"](lambda n: src.read(min(n,317)), dst, len(content))
        self.assertEqual(dst.getvalue(),f"{len(content):012d}".encode()+content)
        for bad in (frame[:-1], b"!" + frame[1:], base64.b64encode(b"a"*len(content))):
            with self.assertRaises(ValueError):
                stage["relay"](io.BytesIO(bad).read,io.BytesIO(),len(content))
        self.assertNotIn("temp-access-credentials", (FILES/"platform-stage-restore").read_text())
        self.assertNotIn("accept-new", (FILES/"platform-stage-restore").read_text())

    def test_peer_size_and_eof(self):
        body = b"example"
        data = b"000000000007"+body
        scope = dict(SEALED_SIZE=7)
        exec("def fetch("+stage["REMOTE"].split("def fetch(",1)[1].split("def unpack(",1)[0],scope)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            for i, bad in enumerate((data+b"x",data[:-1],data[1:],b"000000000008"+body)):
                with self.assertRaises(ValueError):
                    scope["fetch"](io.BytesIO(bad),path/str(i))
            scope["fetch"](io.BytesIO(data),path/"good")
            self.assertEqual((path/"good").read_bytes(), body)

    def test_sealed_object(self):
        import tarfile
        from types import SimpleNamespace
        code = stage["REMOTE"].split("def fetch(",1)[1].split("def restore():",1)[0]
        scope = dict(globals(),env={})
        exec("def fetch("+code,scope)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            archive = root/"sample.tar.gz"
            (root/"sample").write_text("sample message")
            with tarfile.open(archive,"w:gz") as bundle:
                bundle.add(root/"sample","history")
            with self.assertRaises(ValueError):
                scope["unpack"](archive,root/"blocked")
            self.assertFalse((root/"blocked").exists())
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            code = code.replace(code.split('hexdigest() != "')[1].split('"')[0],digest)
            exec("def fetch("+code,scope)
            scope["unpack"](archive,root/"verified")
            self.assertEqual((root/"verified/history").read_text(),"sample message")

    def test_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d)
            root = target/"snapshot/state"
            store = root/"agents/main/agent"
            for path in [root/"workspace-main/memory",store.parent/"sessions",store/"codex-home/sessions",
                         root/"media",root/"projects",root/"knowledge/stores/example/vault"]:
                path.mkdir(parents=True)
                (path/"item").write_text("test")
            memory = root/"workspace-main/MEMORY.md"
            memory.write_text("v1")
            (target/"snapshot/manifest.json").write_text(json.dumps(dict(assets=[
                dict(kind="state",archivePath="snapshot/state")])))
            for path,tables in [(root/"lcm.db",["conversations","messages","summaries"]),
                    (store/"openclaw-agent.sqlite",["transcript_events","session_transcript_archives",
                        "session_transcript_cold_archives","memory_index_chunks"]),
                    (store/"codex-home/thread_history_1.sqlite",[]),(root/"state/openclaw.sqlite",[]),
                    (root/"knowledge/stores/example/state.sqlite",[])]:
                path.parent.mkdir(exist_ok=True)
                with sqlite3.connect(path) as db:
                    for name in tables or ["fixture"]:
                        db.execute("create table "+name+"(id int)")
                        db.execute("insert into "+name+" values(1)")
                db.close()
            (root/"link").symlink_to("projects")
            digest = hashlib.sha256()
            records = [b"d . \0"]
            for p in target.rglob("*"):
                kind = "l" if p.is_symlink() else "d" if p.is_dir() else "f"
                dest = str(p.readlink()) if p.is_symlink() else ""
                records.append(f"{kind} ./{p.relative_to(target)} {dest}\0".encode())
            digest.update(b"".join(sorted(records)))
            for p in sorted((p for p in target.rglob("*") if p.is_file()), key=str):
                digest.update(hashlib.sha256(p.read_bytes()).hexdigest().encode()+b"  ./"+
                              str(p.relative_to(target)).encode()+b"\0")
            code = "def count("+stage["REMOTE"].split("def count(",1)[1]
            code = code.replace(code.split('if digest != "')[1].split('"')[0], digest.hexdigest())
            scope = dict(globals(),home=target.parent,__name__="offline")
            exec("import os\n"+code,scope)
            with redirect_stdout(io.StringIO()) as out:
                scope["inspect"](target)
            self.assertEqual(json.loads(out.getvalue()), [1]*12+[2,1])
            memory.write_text("v2")
            with self.assertRaises(ValueError):
                scope["inspect"](target)


if __name__ == "__main__":
    unittest.main()
