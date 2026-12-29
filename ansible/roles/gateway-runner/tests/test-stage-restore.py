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
        ledger = Mock()
        github = Mock(return_value={"status":"ahead"})
        first, second = "stage-2835-part1", "stage-2835-part2"

        def start(name, sha, **kwargs):
            return dict(event="start", job=name, journal=name, source=sha,
                        command="stage-restore "+sha, operation="stage-restore",
                        target="prod-forge-gateway", **kwargs)

        def qualify(name, records, sha="a"*40):
            approval = direct["Approval"](None, None, None, ["stage-restore", sha, name])
            approval.journal_owner = lambda: ledger
            ledger.journal_entries.return_value = records
            approval.qualify(github, "example", "mock")
            return approval.retry_of

        old = start("stage-2835-restore", "e15117157e44d5a2dc6e3344027ab0b53b38f9be")
        file = start("stage-2835-file", "6ac5a822241d41d020d2ded9cb6df690e3efcd5a", retry_of=old["journal"])
        part = start(first, "a"*40, retry_of=file["journal"])
        self.assertEqual(qualify(first, [old, file]), file["journal"])
        self.assertEqual(qualify(second, [old, file, part]), first)
        self.assertEqual(qualify(second, [old, file, part], "b"*40), first)
        for name, records in (
                (first, []), (first, [old]), (first, [file, old]),
                (first, [old, dict(file, source="c"*40, command="stage-restore "+"c"*40)]),
                (first, [old, dict(file, target="other")]), (first, [old, dict(file, operation="other")]),
                (first, [old, file, part]), (second, [old, file]),
                (second, [old, file, dict(part, retry_of=old["journal"])]),
                (second, [old, file, dict(part, job=file["job"])]),
                (second, [old, file, part, dict(part, event="end", exit=0)]),
                (second, [old, file, part, start(second, "a"*40, retry_of=first)])):
            with self.subTest(name=name, records=records), self.assertRaises(ValueError):
                qualify(name, records)
        github.return_value = {"status":"diverged"}
        with self.assertRaises(ValueError):
            qualify(first, [old, file])
        with self.assertRaises(ValueError):
            qualify(second, [old, file, part], "b"*40)
        for journal in (old["journal"], file["journal"], "stage-2835-part3"):
            with self.assertRaises(ValueError):
                direct["parse_request"](["stage-restore", "a"*40, journal])
        for journal in (old["journal"], file["journal"], first, second):
            status = direct["Approval"](None,None,None,["status",journal])
            self.assertEqual(status.account, "samuel-direct-stage-2835")

    def test_stage_parts_are_the_only_installed_input_owners(self):
        native = runpy.run_path(str(FILES / "platform-ordinary-provider"))["native_admission"]
        job_type = runpy.run_path(str(FILES / "platform-job-context"))["Job"]
        job = job_type.__new__(job_type)
        job.owner, job.sha = "/installed/platform-role-direct", "a"*40
        job.authority = {"kind": "installed"}
        inputs = ["staff-stage-inputs"]
        with patch.dict(native.__globals__, load=Mock(), root_file=Mock(side_effect=ValueError("check owner"))):
            for order in ("stage-2835-part1", "stage-2835-part2"):
                job.owner_args = ["stage-restore", job.sha, order]
                with self.assertRaisesRegex(ValueError, "check owner"):
                    native(job.owner_args, direct_role=True)
                job._policy(inputs, {})
                with self.assertRaises(ValueError):
                    job._policy(inputs + ["extra"], {})
            for order in ("stage-2835-restore", "stage-2835-file", "stage-2835-part3"):
                job.owner_args = ["stage-restore", job.sha, order]
                with self.assertRaisesRegex(ValueError, "invalid fixed direct role"):
                    native(job.owner_args, direct_role=True)
                with self.assertRaises(ValueError):
                    job._policy(inputs, {})
            job.owner_args = ["stage-restore", job.sha, "stage-2835-part1"]
            job.authority = {"kind": "console-release"}
            with self.assertRaises(ValueError):
                job._policy(inputs, {})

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
                return b"age1" + b"a"*58 + b" 0 " + b"0"*64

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
        ssh.stdout = io.BytesIO(b"Ready for sealed file age1"+b"a"*58+b" 0 "+hashlib.sha256(b"").hexdigest().encode()+bytes([10])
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
                        upload=stream), patch("threading.Timer", side_effect=timers) as timer, redirect_stdout(io.StringIO()):
            sender["send"].__globals__["os"].name = "nt"
            sender["send"]("a"*40,stage["ORDER"])
        self.assertEqual([item.args[0] for item in timer.call_args_list], [7200, 14400])
        timers[1].cancel.assert_called_once_with()

    def test_workstation_relay(self):
        content = b"age-encryption.org/v1\n" + bytes(range(256))*450
        def encode(data):
            wire = data.replace(b"}",b"}]").replace(b"~",b"}^")
            return f"{len(wire):06d}".encode()+wire
        frame = encode(content[:65536])+encode(content[65536:])
        src, dst = io.BytesIO(frame), io.BytesIO()
        stage["relay"](lambda n: src.read(min(n,317)), dst, len(content))
        self.assertEqual(dst.getvalue(),f"{len(content):012d}".encode()+content)
        for bad in (frame[:-1], b"!" + frame[1:], frame.replace(b"age-", b"xxx-"),
                    frame.replace(b"}^", b"}?"), b"999999"):
            with self.assertRaises(ValueError):
                stage["relay"](io.BytesIO(bad).read,io.BytesIO(),len(content))
        self.assertNotIn("temp-access-credentials", (FILES/"platform-stage-restore").read_text())
        self.assertNotIn("accept-new", (FILES/"platform-stage-restore").read_text())

    def test_checkpoint(self):
        import os
        scope = dict(globals(), os=os, LAYOUT=(7,7), SIZES=(7,7))
        exec("def fetch("+stage["REMOTE"].split("def fetch(",1)[1].split("def restore():",1)[0],scope)
        def decrypt(*args):
            Path(args[-2]).write_bytes(Path(args[-1]).read_bytes())
        scope["run"] = decrypt
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            folder = tmp/"parts"
            checkpoint = scope["checkpoint"]
            self.assertEqual(checkpoint(folder,False), (0,hashlib.sha256(b"").hexdigest()))
            first = b"000000000007example"
            with self.assertRaises(ValueError):
                scope["stage_parts"](io.BytesIO(first+first[:-1]), folder, 0, "key", tmp)
            self.assertEqual(checkpoint(folder,True), (1,hashlib.sha256(b"example").hexdigest()))
            (tmp/"sealed").unlink()
            scope["stage_parts"](io.BytesIO(b"000000000007another"),folder,1,"fresh",tmp)
            self.assertEqual((folder/"0").read_bytes()+(folder/"1").read_bytes(), b"exampleanother")
            with self.assertRaises(ValueError):
                checkpoint(folder,True)
            (folder/"1").unlink()
            (folder/"0").chmod(0o644)
            with self.assertRaises(ValueError):
                checkpoint(folder,True)
            (folder/"0").unlink()
            (folder/"0").symlink_to("missing")
            with self.assertRaises(ValueError):
                checkpoint(folder,True)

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
