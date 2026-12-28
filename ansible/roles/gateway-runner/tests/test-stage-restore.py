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

    def test_read_grant(self):
        recipient = "age1"+"x"*58
        descriptor = "test/offsite/source"
        restore = stage["restore_config"]
        for failed in (False, True):
            mint, parent, child = Mock(ACCOUNT_ID="example"), Mock(), Mock()
            mint.Api.side_effect = [parent,child]
            parent.request.side_effect = [{"result":[]},{"result":{"id":"a"*32,"value":"test"}},{}]
            child.request.return_value = {"result":dict(accessKeyId="test",secretAccessKey="test",sessionToken="test")}
            send = Mock(side_effect=ValueError if failed else None)
            with patch.dict(restore.__globals__, SOURCE_BINDING=hashlib.sha256(descriptor.encode()).hexdigest()):
                if failed:
                    with self.assertRaises(ValueError):
                        restore(mint,descriptor,recipient,send)
                else:
                    restore(mint,descriptor,recipient,send)
            parent.request.assert_called_with("DELETE","user/tokens/"+"a"*32)
            body = child.request.call_args.args[2]
            self.assertEqual(body["objects"],["offsite/stage-2835/"+recipient+".age"])
            self.assertEqual(body["permission"],"object-read-only")
            self.assertEqual(body["ttlSeconds"],5400)
            child.close.assert_called_once()
            parent.close.assert_called_once()
        with self.assertRaises(ValueError):
            restore(None,"other","test",None)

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
            settings = dict(accountId="f"*32, bucket="test", prefix="private/export",
                            accessKeyId="fixture-id",secretAccessKey="fixture-password",
                            sessionToken="fixture-session")
            request = {"object":"stage-2835/sample.age","settings":settings}
            with patch("subprocess.run",return_value=SimpleNamespace(stdout=b"200")) as curl:
                scope["fetch"](request,root/"output")
                argv = curl.call_args.args[0]
                self.assertTrue(argv[-1].endswith("/test/private/export/stage-2835/sample.age"))
                self.assertNotIn("fixture-",str(argv))
                self.assertIn(b"fixture-session",curl.call_args.kwargs["input"])
                curl.return_value.stdout = b"403"
                with self.assertRaises(ValueError):
                    scope["fetch"](request,root/"output")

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
