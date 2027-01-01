"""Offline tests for the single attended restore."""
import hashlib
import io
import json
import runpy
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing, redirect_stdout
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


class PrivateResumeAdmission(unittest.TestCase):
    def setUp(self):
        self.direct = runpy.run_path(str(FILES / "platform-role-direct"))
        self.argv = ["stage-service", "a"*40, "stage-2835-service"]
        self.github = Mock(return_value={"status": "ahead"})
        self.entries = []
        for name, source in (("stage-2835-restore", "e15117157e44d5a2dc6e3344027ab0b53b38f9be"),
                             ("stage-2835-file", "6ac5a822241d41d020d2ded9cb6df690e3efcd5a"),
                             ("stage-2835-part1", "4c1418283ae5413adea33305805ef942604fd76a")):
            who = dict(journal=name, job=name, operation="stage-restore", target="prod-forge-gateway",
                       source=source, staff_subject="fixture", proof_sha256=hashlib.sha256(name.encode()).hexdigest())
            if self.entries:
                who["retry_of"] = self.entries[-1]["journal"]
            self.entries.append(dict(who, event="start", command="stage-restore "+source))
        self.entries.append(dict(who, event="end", result="done", exit=0))
        boot_sha = "15f38fbe2754378794facfba9e58583d183d73bc"
        self.entries.append(dict(event="start", journal="stage-2835-boot", job="boot", operation="stage-boot",
                                 source=boot_sha, command="stage-boot "+boot_sha, target="prod-forge-gateway",
                                 staff_subject="fixture", proof_sha256="d"*64))

        sha = "4cdaa4b0dea895cfbc58d0360fd989887eae85bb"
        self.entries.append(dict(event="start", journal="stage-2835-resume", job="resume", operation="stage-resume",
                                 source=sha, command="stage-resume "+sha, target="prod-forge-gateway",
                                 retry_of="stage-2835-boot", staff_subject="fixture", proof_sha256="e"*64))

        sha = "6ddfa77fe1d56207a3053db8b4b7a0842da29b58"
        identity = dict(journal="stage-2835-launch", job="launch", operation="stage-launch",
                        source=sha, target="prod-forge-gateway", retry_of="stage-2835-resume",
                        staff_subject="fixture", proof_sha256="b"*64)
        self.entries.extend([dict(identity, event="start", command="stage-launch "+sha),
                             dict(identity, event="end", exit=0, result="done")])

    def test_browser_requires_exact_service_receipt(self):
        self.argv = ["stage-inspect", "a"*40, "stage-2835-inspect"]
        sha = self.direct["STAGE_SERVICE_SOURCE"]
        identity = dict(journal="stage-2835-service", job="service", operation="stage-service",
                        source=sha, target="prod-forge-gateway", staff_subject="fixture", proof_sha256="f"*64)
        rows = self.entries + [dict(identity, event="start", command="stage-service "+sha),
                               dict(identity, event="end", result="done", exit=0)]
        self.direct["stage_service_receipt"](rows)
        check = self.direct["STAGE_CHECK_SOURCE"]
        prior = dict(event="start", journal="stage-2835-browser-check", operation="stage-browser-check",
                     command="stage-browser-check "+check, job="check", source=check,
                     target="prod-forge-gateway", staff_subject="fixture", proof_sha256="9"*64)
        with self.assertRaises(ValueError):
            self.qualify(rows)
        rows.append(prior)
        with self.assertRaises(ValueError):
            self.qualify(rows)
        sha=self.direct["STAGE_WEB_SOURCE"]
        web=dict(identity,journal="stage-2835-web",job="web",source=sha,
                 proof_sha256="7"*64,operation="stage-web")
        rows.extend([dict(web,event="start",command="stage-web "+sha),
                     dict(web,event="end",result="done",exit=0)])
        with self.assertRaises(ValueError):
            self.qualify(rows)
        sha=self.direct["STAGE_IDENTITY_SOURCE"]
        before=dict(identity,journal="stage-2835-identity",job="identity",source=sha,
                    proof_sha256="6"*64,operation="stage-identity")
        rows.extend([dict(before,event="start",command="stage-identity "+sha),
                     dict(before,event="end",result="done",exit=0)])
        with self.assertRaises(ValueError):
            self.direct["parse_request"](["stage-identity",sha,"stage-2835-identity"])
        with self.assertRaises(ValueError):
            self.qualify(rows)
        sha=self.direct["STAGE_PROFILE_SOURCE"]
        rows.append(dict(identity,event="start",journal="stage-2835-history",job="history",source=sha,
                         command="stage-history "+sha,proof_sha256="5"*64,operation="stage-history"))
        self.qualify(rows)
        with self.assertRaises(ValueError):
            self.direct["parse_request"](["stage-history",sha,"stage-2835-history"])
        self.argv=["stage-relink","a"*40,"stage-2835-relink"]
        with self.assertRaises(ValueError):
            self.qualify(rows)
        check=dict(identity,journal="stage-2835-inspect",job="inspect",source="a"*40,
                   proof_sha256="4"*64,operation="stage-inspect")
        rows.extend([dict(check,event="start",command="stage-inspect "+"a"*40),
                     dict(check,event="end",result="done",exit=0)])
        self.argv=["stage-relink","b"*40,"stage-2835-relink"]
        with self.assertRaises(ValueError):
            self.qualify(rows)
        self.argv=["stage-relink","a"*40,"stage-2835-relink"]
        self.qualify(rows)
        with self.assertRaises(ValueError):
            self.direct["parse_request"](["stage-web",sha,"stage-2835-web"])
        for key in rows[-2]:
            with self.assertRaises(ValueError):
                self.qualify(rows[:-2]+[dict(rows[-2],**{key:""}),rows[-1]])
        for key in prior:
            with self.assertRaises(ValueError):
                self.qualify(rows[:-1]+[dict(prior, **{key: ""})])
        for bad in (self.entries, rows[:-1], rows+rows[-2:], rows[:-1]+[dict(rows[-1],exit=1)],
                    rows[:-1]+[dict(rows[-1],staff_subject="other")]):
            with self.assertRaises(ValueError):
                self.qualify(bad)
        for wrong in (self.argv+["extra"], self.argv[:2]+["stage-2835-service"]):
            with self.assertRaises(ValueError):
                self.direct["parse_request"](wrong)

        source=self.direct["RESTORED_SOURCE"]
        journal="stage-2835-standard"
        check=dict(check, source=source)
        restored=dict(identity,journal="stage-2835-relink",job="relinked",source=source,
                      proof_sha256="3"*64,operation="stage-relink")
        prior=rows[:16]+[dict(check,event="start",command="stage-inspect "+source),
                         dict(check,event="end",result="done",exit=0),
                         dict(restored,event="start",command="stage-relink "+source),
                         dict(restored,event="end",result="done",exit=0)]
        cmd=["stage-standard","a"*40,journal]
        approval=self.direct["Approval"](None,None,None,cmd)
        self.assertEqual(approval.account, "samuel-direct-standard")
        self.assertEqual(self.direct["Approval"](None,None,None,["status",journal]).account,approval.account)
        ledger=Mock()
        def check_prior(records, current):
            ledger.journal_entries.side_effect=[current,records]
            with patch.object(self.direct["JournalOwner"],"journal_owner",return_value=ledger):
                approval.qualify(self.github,"example","mock")
        check_prior(prior,[])
        for bad in (prior[:-1],prior+prior[-1:],prior[:-1]+[dict(prior[-1], exit=False)],
                    prior[:-1]+[dict(prior[-1], source="d"*40)],prior[:-1]+[dict(prior[-1], result="failed")]):
            with self.assertRaises(ValueError):
                check_prior(bad,[])
        with self.assertRaises(ValueError):
            check_prior(prior,[dict(prior[-1], journal=journal)])
        for wrong in (cmd+["apply"],cmd[:2]+["stage-2835-relink"]):
            with self.assertRaises(ValueError):
                self.direct["parse_request"](wrong)

    def test_engine_requires_completed_standard_check(self):
        source=self.direct["STANDARD_SOURCE"]
        identity=dict(journal="stage-2835-standard", operation="stage-standard", source=source,
                      job="test", target="prod-forge-gateway", staff_subject="fixture", proof_sha256="e"*64)
        start=dict(identity, event="start", command="stage-standard "+source)
        end=dict(identity, event="end", result="done", exit=0)
        check=self.direct["standard_receipt"]
        check([start,end], identity)
        for rows in ([], [start], [start,end,end], [start,dict(end,exit=False)],
                     [dict(start, retry_of="old"),end],[start,dict(end,source="a"*40)],
                     [start,dict(end,staff_subject="different")],[start,dict(end,result="failed")]):
            with self.assertRaises(ValueError):
                check(rows,identity)
        cmd=["stage-engine","d"*40,"stage-2835-engine"]
        self.assertEqual(self.direct["Approval"](None,None,None,cmd).account,"samuel-direct-standard")
        with self.assertRaises(ValueError):
            self.direct["parse_request"](cmd[:2]+["stage-2835-standard"])

    def test_runtime_check_requires_exact_interruption(self):
        src=self.direct["STANDARD_SOURCE"]
        old=dict(journal="stage-2835-standard", operation="stage-standard", source=src,
                 job="first", target="prod-forge-gateway", staff_subject="fixture", proof_sha256="e"*64)
        pair=[dict(old,event="start",command="stage-standard "+src),dict(old,event="end",result="done",exit=0)]
        sha=self.direct["ENGINE_SOURCE"]
        pending=dict(old,event="start",operation="stage-engine",journal="stage-2835-engine",
                     source=sha,job="second",command="stage-engine "+sha)
        check=self.direct["interrupted_engine"]
        check(pair+[pending],pending,old)
        for change in (dict(source="f"*40),dict(event="end"),dict(staff_subject="other"),
                       dict(job="first"),dict(result="done"),dict(operation="stage-standard")):
            wrong=dict(pending,**change)
            with self.assertRaises(ValueError):
                check(pair+[wrong],wrong,old)
        for rows,latest in ((pair,None),(pair+[pending],None),(pair+[pending,pending],pending)):
            with self.assertRaises(ValueError):
                check(rows,latest,old)
        cmd=["stage-runtime-check","d"*40,"stage-2835-runtime-check"]
        self.assertEqual(self.direct["Approval"](None,None,None,cmd).account,"samuel-direct-standard")
        with self.assertRaises(ValueError):
            self.direct["parse_request"](cmd[:2]+["stage-2835-engine"])

    def test_host_enrollment_requires_completed_comparison(self):
        source = self.direct["HOST_PROOF_SOURCE"]
        same = dict(job="fixture", staff_subject="holder", proof_sha256="a"*64, target=self.direct["TARGET"],
                    operation="stage-host-proof", journal="stage-2835-host-proof", source=source)
        start = dict(same, event="start", command="stage-host-proof "+source)
        end = dict(same, event="end", result="done", exit=0)
        check = self.direct["completed_host_proof"]
        self.assertEqual(check([start,end]), "holder")
        for rows in ([], [start], [start,end,end], [end,start], [dict(start,exit=0),end],
                     [dict(start,command="other"),end], [start,dict(end,exit=False)]):
            with self.assertRaises(ValueError):
                check(rows)
        for name in (*same, "result", "retry_of", "recovery_of"):
            with self.subTest(field=name), self.assertRaises(ValueError):
                check([start,dict(end, **{name:"other"})])

    def test_inactive_package_requires_matching_enrollment_and_distinct_approvals(self):
        d = self.direct
        def pair(operation, source, token):
            row = dict(job=token, staff_subject="holder", proof_sha256=token*64, target=d["TARGET"],
                       operation=operation, journal=d["PROFILE_JOBS"][operation], source=source)
            return [dict(row, event="start", command=operation+" "+source),
                    dict(row, event="end", result="done", exit=0)]
        rows = pair(d["HOST_PROOF"], d["HOST_PROOF_SOURCE"], "a")
        rows += pair(d["HOST_ENROLL"], d["HOST_ENROLL_SOURCE"], "b")
        binding = ("c"*64, "d"*64)
        rows[-1].update(machine_sha256=binding[0], boot_sha256=binding[1])
        check = d["completed_host_enrollment"]
        self.assertEqual(check(rows), ("holder", binding))
        for bad in [rows[:2], rows[::-1], rows+rows, rows[:-1]]:
            with self.assertRaises(ValueError):
                check(bad)
        for change in (dict(exit=False), dict(job="a"), dict(staff_subject="other"),
                       dict(target="other"), dict(source="a"*40), dict(boot_sha256=binding[0]),
                       dict(machine_sha256=None), dict(result="pending"), dict(retry_of="old")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check(rows[:-1]+[dict(rows[-1], **change)])
        for key in ("job", "proof_sha256"):
            with self.assertRaises(ValueError):
                check(rows[:2]+[dict(r, **{key: rows[0][key]}) for r in rows[2:]])
        cmd = [d["HOST_PACKAGE"], "e"*40, "stage-2835-host-package"]
        owner = d["Approval"](None, None, None, cmd)
        self.assertEqual(owner.account, d["PROOF_ACCOUNT"])
        self.assertEqual(d["Approval"](None, None, None, ["status", cmd[-1]]).account, owner.account)
        with self.assertRaises(ValueError):
            d["parse_request"](cmd[:2]+["stage-2835-host-enroll"])
        owner.journal_owner = Mock()
        owner.journal_owner.return_value.journal_entries.return_value = rows + [
            dict(event="start", job="p", journal=cmd[-1])]
        with self.assertRaisesRegex(ValueError, "already used"):
            owner.qualify(None, None, None)

    def test_inactive_package_has_no_engine_or_login_dispatch(self):
        run = stage["run_stage_play"]
        customer = Mock(ROBOFORGE_SSH_ARGS="pinned", DEPLOY_KEY="fixture")
        expected = ("a"*64, "b"*64)
        meta = {"server": "a"*8+"-1111-2222-3333-"+"b"*12}
        def verify(argv, **kwargs):
            self.assertEqual(argv[3:], ["playbooks/stage-support-package.yml"])
            self.assertEqual(kwargs["pass_fds"], (10, 11))
            inventory = json.loads(Path(argv[2]).read_text())
            self.assertEqual(list(inventory), ["support_package_pilot"])
            hosts = inventory["support_package_pilot"]["hosts"]
            self.assertEqual(list(hosts), [stage["HOST"]])
            data = hosts[stage["HOST"]]
            self.assertEqual((data["stage_machine_digest"], data["stage_boot_digest"]), expected)
            return Mock(returncode=0)
        with tempfile.TemporaryDirectory() as dest, patch.object(subprocess, "run", side_effect=verify) as call:
            guard = Mock()
            args = (customer, meta, {}, dest, (10, 11))
            with self.assertRaises(ValueError):
                run(*args, guard, package=expected[:1])
            with self.assertRaises(TimeoutError):
                run(*args, Mock(side_effect=TimeoutError), package=expected)
            call.assert_not_called()
            with redirect_stdout(io.StringIO()):
                run(*args, guard, package=expected)
            self.assertEqual(guard.call_count, 2)
            self.assertEqual(call.call_count, 1)

    def test_host_enrollment_private_receipt(self):
        cmd = ["stage-host-enroll","a"*40,"stage-2835-host-enroll"]
        owner = self.direct["Approval"](None,None,None,cmd)
        self.assertEqual(owner.account, "samuel-direct-host-proof")
        self.assertEqual(self.direct["Approval"](None,None,None,["status",cmd[-1]]).account,owner.account)
        with self.assertRaises(ValueError):
            self.direct["parse_request"](cmd[:2]+["stage-2835-host-proof"])
        owner.journal_owner = Mock()
        owner.journal_owner.return_value.journal_entries.return_value = [
            {"event":"start","job":"used","journal":cmd[-1]}]
        with self.assertRaisesRegex(ValueError, "already used"):
            owner.qualify(None,None,None)
        journals = Mock()
        owner.approved = journals, {"journal":cmd[-1]}
        owner.host_observation = ("invalid","b"*64)
        with self.assertRaises(ValueError):
            owner.finish(0)
        journals.journal_append.assert_not_called()
        source = Mock()
        source.selected.return_value = cmd[1]
        owner.admitted_session = Mock(return_value=1)
        owner.session = 1
        observe = stage["observe_stage_host"]
        with patch.dict(observe.__globals__, compare_stage_host=Mock(return_value=("a"*64,"b"*64))), redirect_stdout(io.StringIO()) as output:
            observe(owner, source, cmd[1], None, Mock(), {}, {})
            owner.finish(0)
        self.assertEqual(output.getvalue(),"")
        journals.journal_append.assert_called_once_with(owner.account, dict(
            journal=cmd[-1], event="end",result="done",exit=0,
            machine_sha256="a"*64,boot_sha256="b"*64),durable=True)

    def test_machine_proof_is_separate(self):
        cmd = ["stage-host-proof", "d"*40, "stage-2835-host-proof"]
        for argv in (cmd, ["status", cmd[-1]]):
            self.assertEqual(self.direct["Approval"](None,None,None,argv).account,
                             "samuel-direct-host-proof")
        for bad in (cmd[:2]+["stage-2835-engine"], cmd+["other"], ["stage-engine", *cmd[1:]]):
            with self.assertRaises(ValueError):
                self.direct["parse_request"](bad)

    def test_machine_proof_refuses_replay_and_interrupted_admission(self):
        cmd = ["stage-host-proof", "d"*40, "stage-2835-host-proof"]
        approval = self.direct["Approval"](None,None,None,cmd)
        approval.journal_owner = Mock()
        approval.journal_owner.return_value.journal_entries.return_value = [
            {"event":"start", "job":"used", "journal":cmd[-1]}]
        with self.assertRaisesRegex(ValueError, "already used"):
            approval.qualify(None,None,None)
        observe = stage["observe_stage_host"]
        for session, sources in (([1,2], [cmd[1],cmd[1]]), ([1,1], [cmd[1],"x"*40])):
            owner, source = Mock(session=1), Mock()
            owner.admitted_session.side_effect = session
            source.selected.side_effect = sources
            compare = Mock()
            with patch.dict(observe.__globals__, compare_stage_host=compare), redirect_stdout(io.StringIO()) as output:
                with self.assertRaisesRegex(ValueError, "lost admission"):
                    observe(owner,source,cmd[1],None,Mock(),{}, {})
                compare.assert_called_once()
                self.assertEqual(output.getvalue(), "")

    def test_machine_proof_requires_matching_pin_and_stable_boot(self):
        import base64
        import uuid
        server, boot = str(uuid.uuid4()), str(uuid.uuid4())
        key = "ssh-ed25519 " + base64.b64encode(
            bytes.fromhex("0000000b7373682d6564323535313900000020")+bytes(range(32))).decode()
        pin = stage["BUILD"]+" "+key
        rows = [boot, stage["HOST"], server, key+" fixture", boot]
        customer = Mock()
        customer.valid_roboforge_host_key.side_effect = lambda text: text == key
        customer.ROBOFORGE_SSH_ARGS = "-o StrictHostKeyChecking=yes"
        customer.DEPLOY_KEY = "fixture"
        def check(lines, known=pin):
            customer.bounded_observation.side_effect = [
                (stage["HOST"]+"\n"+server+"\n").encode(), "\n".join(lines).encode()]
            with patch.object(subprocess, "check_output", return_value=known):
                return stage["compare_stage_host"](customer, {"server":server}, {}, Path)
        machine, current = check(rows)
        reboot = str(uuid.uuid4())
        after, changed = check([reboot,*rows[1:4],reboot])
        self.assertEqual(machine, after)
        self.assertNotEqual(current, changed)
        for digest in (machine,current,changed):
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
        argv = customer.bounded_observation.call_args.args[0]
        self.assertIn("HostKeyAlgorithms=ssh-ed25519", argv)
        self.assertIn("-T", argv)
        self.assertIn("UpdateHostKeys=no", argv)
        self.assertNotIn("sudo", argv[-1])
        for pos, value in enumerate(["invalid", "other", str(uuid.uuid4()), key+"x", str(uuid.uuid4())]):
            with self.subTest(pos=pos), self.assertRaises(ValueError):
                check(rows[:pos]+[value]+rows[pos+1:])
        for known in ("", pin+"\n"+pin, pin.replace("ed25519","rsa")):
            with self.assertRaises(ValueError):
                check(rows, known)
        with self.assertRaises(ValueError):
            check(rows+["extra"])
        with patch("time.monotonic", side_effect=[0,61]), self.assertRaises(ValueError):
            check(rows)

    def test_runtime_status_restricts_output(self):
        with redirect_stdout(io.StringIO()) as out:
            stage["report_runtime"](b"runtime="+b"1"*17)
            self.assertIn("other-5900=1",out.getvalue())
            for bad in (b"runtime=1",b"runtime="+b"0"*17+b" ",b"runtime="+b"X"*17):
                with self.assertRaises(ValueError):
                    stage["report_runtime"](bad)
        with self.assertRaises(ValueError):
            stage["prepare_history"](None, None, None, None, None, False, True, True)

    def test_runtime_missing_account_no_docker_commands(self):
        funcs=runpy.run_path(str(FILES/"stage-runtime-check.py"), init_globals={
            "os":__import__("os"),"pwd":__import__("pwd"),"subprocess":subprocess,
            "Path":Path,"isolated":lambda ctl:123,"require":self.assertTrue,"probe_socket":Mock()})
        with patch.object(Path,"exists",return_value=False), patch("pwd.getpwnam",side_effect=KeyError), patch("grp.getgrnam",side_effect=KeyError), \
                patch("os.path.lexists",return_value=False), patch("subprocess.run",return_value=Mock(returncode=1)) as run, \
                redirect_stdout(io.StringIO()) as out:
            funcs["runtime_check"](lambda *args:b"not-found",123)
            self.assertEqual(out.getvalue().strip(),"runtime=00100000000001000")
            self.assertEqual(run.call_count,3)
            stage["report_runtime"](out.getvalue().strip().encode())

    def test_engine_single_host_play(self):
        customer=Mock(ROBOFORGE_SSH_ARGS="pinned", DEPLOY_KEY="fixture")
        server=fixture()[1]["vultr_instance"]["id"]
        def run(args,**opts):
            self.assertEqual(args[0:2],["ansible-playbook","-i"])
            self.assertEqual(args[3:],["playbooks/stage-runtime.yml"])
            hosts=json.loads(Path(args[2]).read_text())["all"]["hosts"]
            self.assertEqual(list(hosts),[stage["HOST"]])
            self.assertEqual(hosts[stage["HOST"]]["ansible_host"],stage["BUILD"])
            self.assertEqual(hosts[stage["HOST"]]["stage_expected_instance"],server)
            self.assertEqual(opts["pass_fds"],(12,15))
            self.assertEqual(opts["env"]["ANSIBLE_SSH_ARGS"],"pinned")
            self.assertEqual(opts["env"]["ANSIBLE_HOST_KEY_CHECKING"],"true")
            self.assertEqual(opts["stdout"],subprocess.DEVNULL)
            return Mock(returncode=0)
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            guard=Mock()
            with patch("subprocess.run",side_effect=run):
                stage["install_engine"](customer,dict(server=server),{},tmp,(12,15),guard)
                self.assertEqual(guard.call_count,2)
            with patch("subprocess.run",return_value=Mock(returncode=1)),self.assertRaises(ValueError):
                stage["install_engine"](customer,dict(server=server),{},tmp,(12,15),guard)

    def test_standard_read_only(self):
        script = stage["boot_script"](FILES).removesuffix("main()\n")
        scope={}
        exec(script+"\n".join((FILES/("stage-"+name+".py")).read_text()
                              for name in ("service","web","identity","history","standard")),scope)
        import grp
        with patch("pwd.getpwnam",side_effect=KeyError), patch.object(grp,"getgrnam",side_effect=KeyError), \
             patch("os.path.lexists",return_value=False) as exists:
            self.assertTrue(scope["fresh_customer"]())
            for path in ("/home/openclaw","/etc/arcforge-isolated-v1"):
                exists.side_effect=lambda p: p==path
                self.assertFalse(scope["fresh_customer"]())
        with patch("pwd.getpwnam",return_value=object()):
            self.assertFalse(scope["fresh_customer"]())
        with self.assertRaises(ValueError):
            stage["execute"](Mock(argv=["stage-standard","a"*40,"stage-2835-standard"],
                                  sha="a"*40,account="samuel-direct-stage-2835"),None)

    def test_transition_stop_and_socket_failures(self):
        script = stage["boot_script"](FILES)
        for fault in ("stop","status","override","health","disable"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as tmp:
                scope = {}
                exec(script.removesuffix("main()\n") + (FILES/"stage-service.py").read_text()
                     + "\n" + (FILES/"stage-web.py").read_text(),scope)
                for name in ("OVERRIDE","RESET","PROXY","LISTEN","SOCK"):
                    scope[name] = Path(tmp)/scope[name].name
                if fault=="override":
                    scope["OVERRIDE"].mkdir()
                scope["signal"]=Mock()
                scope["probe_socket"]=Mock(side_effect=ConnectionError)
                old,new=scope["UNIT"],scope["DURABLE"]
                listen=scope["LISTEN"].name
                states={old:b"active",new:b"inactive",listen:b"inactive"}
                first=True
                def ctl(command,*args):
                    nonlocal first
                    unit=args[-1] if command in ("enable","disable") else args[0] if args else None
                    if command=="stop":
                        states[unit]=b"inactive"
                        if unit==old and fault=="stop":
                            raise TimeoutError
                    if command=="show":
                        if unit==old and first and fault=="status":
                            first=False
                            raise ConnectionError
                        if args[2]=="DropInPaths":
                            if unit!=new:
                                return b""
                            return bytes(scope["RESET"])+(b" "+bytes(scope["OVERRIDE"]) if scope["OVERRIDE"].is_file() else b"")
                        if args[2]=="FragmentPath":
                            return bytes(Path(tmp)/unit)
                        return {"MainPID":b"0" if unit==old else b"32","ActiveState":states.get(unit,b"inactive"),
                                "LoadState":b"loaded","PrivateNetwork":b"yes","SubState":b"running"}[args[2]]
                    if command=="disable":
                        if fault=="disable":
                            raise RuntimeError("disable failed")
                        states[unit]=b"inactive"
                    if command in ("start","enable"):
                        if command=="start":
                            self.assertEqual(states[old],b"inactive")
                        states[unit]=b"active"
                    if command=="is-active":
                        return states[unit]
                    return b"enabled"
                if fault=="disable":
                    with self.assertRaisesRegex(RuntimeError,"disable failed"):
                        scope["transition"](ctl,[])
                    continue
                with self.assertRaises(OSError):
                    scope["transition"](ctl,[])
                self.assertEqual(states,{old:b"inactive",new:b"active",listen:b"inactive"})
                self.assertFalse(scope["OVERRIDE"].is_file())

    def test_identity_is_fixed_and_rejects_redirects(self):
        helper = runpy.run_path(str(FILES/"stage-identity-request.py"))
        connection = Mock()
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"fixture":true}'
        with patch.object(helper["http"].client,"HTTPSConnection",connection):
            for data in (b"bad\n", b"a.b.c\r\n", b"a.b.c\nurl", b"a.b."+b"x"*33000+b"\n"):
                with self.assertRaises(ValueError):
                    helper["identity"](data)
            connection.assert_not_called()
            self.assertEqual(helper["identity"](b"fixture.only.example\n"),response.read.return_value)
            self.assertEqual(connection.call_args.args,("arcforgelabs.cloudflareaccess.com",))
            self.assertTrue(connection.call_args.kwargs["context"].check_hostname)
            self.assertEqual(connection.return_value.request.call_args.args,
                             ("GET","/cdn-cgi/access/get-identity"))
            for code,body in ((302,b"{}"), (403,b"{}"), (200,b"[]"), (200,b" "*131073)):
                response.status, response.read.return_value = code,body
                with self.assertRaises(ValueError):
                    helper["identity"](b"fixture.only.example\n")

    def test_history_profile_preserves_protection(self):
        scope={}
        script=stage["boot_script"](FILES)
        exec(script.removesuffix("main()\n")+"\n".join((FILES/name).read_text() for name in
            ("stage-service.py","stage-web.py","stage-identity.py","stage-history.py")),scope)
        members=["admin@example.invalid"]
        original=scope["browser_script"](script,members)
        new=scope["roster_script"](original,members)
        compile(new,"<test>","exec")
        self.assertIn("avatars/avatar.jpg",new)
        self.assertIn("OPENCLAW_SKIP_CRON",new)
        self.assertIn(repr(scope["web_config"](members)),new)
        with self.assertRaises(ValueError):
            scope["roster_script"](original,["other@example.invalid"])

    def test_history_rollback_after_exchange(self):
        scope={}
        script=stage["boot_script"](FILES)
        exec(script.removesuffix("main()\n")+"\n".join((FILES/name).read_text() for name in
            ("stage-service.py","stage-web.py","stage-identity.py","stage-history.py")),scope)
        for moved in (False,True):
            scope.update(stop_writer=Mock(),isolated=Mock(),probe_socket=Mock(),worker=Mock(),
                         identity_of=Mock(side_effect=[2,1,1] if moved else [1,1]))
            with tempfile.TemporaryDirectory() as tmp:
                for name in ("MASK","HISTORY","HOLD","PERMIT"):
                    scope[name]=Path(tmp)/scope[name].name
                    scope[name].touch()
                def ctl(*args):
                    if "ActiveState" in args:
                        return b"inactive"
                    if "InaccessiblePaths" in args:
                        return b"-"+bytes(scope["OTHER"])
                    if "DropInPaths" in args:
                        keys=["RESET","OVERRIDE","SIGNED","PREVIOUS_MASK","MASK"]
                        if scope["HOLD"].exists():
                            keys.append("HOLD")
                        return b" ".join(bytes(scope[k]) for k in keys)
                    if args[0]=="start":
                        self.assertTrue(scope["MASK"].exists())
                        self.assertFalse(scope["HOLD"].exists())
                scope["recover_history"](ctl,1,[scope["HISTORY"]])
                self.assertEqual(scope["worker"].call_count,int(moved))
                scope["probe_socket"].assert_called_once()
                self.assertTrue(scope["MASK"].exists())
                self.assertFalse(scope["HISTORY"].exists())
                self.assertFalse(scope["PERMIT"].exists())
                self.assertIn("ConditionPathExists=/run/",scope["HOLD_DEF"])
                with self.assertRaises(ValueError):
                    scope["guard_paths"](Mock(return_value=b""))

    def test_history_detects_wal_change_during_copy(self):
        helper=runpy.run_path(str(FILES/"stage-data.py"))
        with tempfile.TemporaryDirectory() as root:
            p=Path(root).resolve()/"sample.sqlite"
            p.touch()
            def write_wal(*args):
                p.with_name(p.name+"-wal").touch()
            with patch.object(helper["shutil"],"copyfile",side_effect=write_wal):
                with self.assertRaises(ValueError):
                    helper["stable_copy"](p,p.parent)

    def test_history_checks_semantics_not_ordinals(self):
        helper=runpy.run_path(str(FILES/"stage-data.py"))
        with closing(sqlite3.connect(":memory:")) as old, closing(sqlite3.connect(":memory:")) as live:
            old.execute("create table cron_jobs(id text primary key, enabled integer not null, extra text)")
            for column,allowed in (("enabled integer not null",True),("enabled integer",False),
                                   ("enabled text not null",False),("enabled integer not null default 0",False)):
                live.execute("create table cron_jobs(id text primary key, extra text, "+column+")")
                self.assertEqual(helper["same_columns"](old,live,"cron_jobs"),allowed)
                live.execute("drop table cron_jobs")

    def test_history_refuses_existing_jobs(self):
        helper=runpy.run_path(str(FILES/"stage-data.py"))
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("create table cron_jobs(store_key text)")
            db.execute("insert into cron_jobs values('/home/fixture/cron/jobs.json')")
            db.execute("create table session_groups(name text)")
            with self.assertRaises(ValueError):
                helper["copy_jobs"](db,db,"fixture")
            self.assertEqual(db.execute("select count(*) from cron_jobs").fetchone(),(1,))

    def test_identity_rollback(self):
        scope = {}
        exec(stage["boot_script"](FILES).removesuffix("main()\n") + "\n".join(
             (FILES/name).read_text() for name in ("stage-service.py","stage-web.py","stage-identity.py")),scope)
        for failure in ("probe","disable","lingering"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as tmp:
                for key in ("IDENTITY","SIGNED","BRIDGE"):
                    scope[key]=Path(tmp)/scope[key].name
                restarting=failure!="probe"
                created=[scope["IDENTITY"]]+([scope["SIGNED"]] if restarting else [])
                for p in created:
                    p.touch()
                if failure=="lingering":
                    scope["BRIDGE"].touch()
                scope["isolated"]=Mock(return_value=42 if restarting else 41)
                scope["probe_socket"]=Mock()
                calls=[]
                def ctl(*args):
                    calls.append(args)
                    if args[0]=="disable" and failure=="disable":
                        raise RuntimeError()
                    return bytes(scope["RESET"])+b" "+bytes(scope["OVERRIDE"])
                if restarting:
                    with self.assertRaisesRegex(ValueError,"reconciliation required for socket"):
                        scope["restore_browser"](ctl,created,41,True)
                    self.assertFalse(scope["SIGNED"].exists())
                    self.assertLess(calls.index(("restart",scope["DURABLE"])),
                                    calls.index(("disable","--now",scope["IDENTITY"].name)))
                else:
                    scope["restore_browser"](ctl,created,41,False)
                    self.assertFalse(any(c[0] in ("stop","restart","start") for c in calls))
                scope["probe_socket"].assert_called()

    def test_identity_scope_and_prerequisites(self):
        script = stage["boot_script"](FILES)
        scope = {}
        exec(script.removesuffix("main()\n") + "\n".join((FILES/name).read_text() for name in
             ("stage-service.py","stage-web.py","stage-identity.py")),scope)
        self.assertIn("SocketMode=0600",scope["IDENTITY_DEF"])
        self.assertIn("DynamicUser=yes",scope["REQUEST_DEF"])
        self.assertIn("StandardError=null",scope["REQUEST_DEF"])
        self.assertEqual(scope["SIGNED_DEF"].count("PrivateNetwork"),0)
        self.assertNotIn("keycloak_new_box", (FILES/"platform-stage-restore").read_text())
        self.assertIn("PrivateNetwork=yes",scope["DEFINITION"])
        original=scope["browser_script"](script,["admin@example.invalid"])
        self.assertEqual(original.count('subprocess.Popen(CLI+["gateway","--port",PORT]'),1)
        with self.assertRaises(ValueError):
            scope["isolated"](Mock(return_value=b"inactive"))

    def test_web_script_isolated(self):
        script = stage["boot_script"](FILES)
        scope = {}
        exec(script.removesuffix("main()\n") + (FILES/"stage-service.py").read_text()
             + "\n" + (FILES/"stage-web.py").read_text(),scope)
        with self.assertRaises(ValueError):
            scope["web_config"]([])
        members = ["admin@example.invalid"]
        auth = scope["web_config"](members)["gateway"]["auth"]
        self.assertEqual(auth["trustedProxy"]["allowUsers"],members)
        self.assertEqual(auth["trustedProxy"]["requiredHeaders"],["cf-access-jwt-assertion"])
        body = scope["browser_script"](script,members)
        self.assertIn('verify_history(STATE, primary)',body)
        self.assertIn('"OPENCLAW_CONFIG_PATH": str(config)',body)
        self.assertIn("PrivateNetwork=yes",scope["PROXY_UNIT"])
        self.assertIn("SocketMode=0600",scope["SOCKET_UNIT"])
        self.assertNotIn("127.0.0.1",scope["SOCKET_UNIT"])
        with self.assertRaises(ValueError):
            self.direct["parse_request"](["stage-browser-check", "a"*40, "stage-2835-browser-check"])

    def test_browser_membership_silent(self):
        import re
        customer = Mock(EMAIL=re.compile(r"[a-z]+@example[.]invalid"))
        customer.keycloak_box_users.return_value = dict(users=[], administrators=["admin@example.invalid"])
        stream = io.StringIO()
        with redirect_stdout(stream):
            stage["check_browser_membership"](customer)
        self.assertNotIn("@",stream.getvalue())
        customer.keycloak_box_users.assert_called_once_with("c6xrrm","brtnrg")
        for bad in ({}, dict(users=[],administrators=[]), dict(users=[],administrators=["invalid"]),
                    dict(users=["extra@example.invalid"],administrators=["admin@example.invalid"]),
                    dict(users=["admin@example.invalid"],administrators=["admin@example.invalid"])):
            customer.keycloak_box_users.return_value = bad
            with self.assertRaises(ValueError):
                stage["check_browser_membership"](customer)

    def qualify(self, rows):
        approval = self.direct["Approval"](None, None, None, self.argv)
        ledger = Mock()
        approval.journal_owner = lambda: ledger
        ledger.journal_entries.return_value = rows
        approval.qualify(self.github, "example", "mock")
        ledger.journal_entries.assert_called_once_with("samuel-direct-stage-2835", strict=True)
        self.assertIsNone(approval.retry_of)

    def test_only_complete_pinned_transfer_and_newer_source(self):
        self.qualify(self.entries)
        source = self.entries[-1]["source"]
        self.github.assert_called_once_with(
            "GET", f"/repos/example/compare/{source}...{self.argv[1]}?per_page=1", "mock")
        for journal in ("stage-2835-boot", "stage-2835-resume", "stage-2835-launch", self.argv[2]):
            status = self.direct["Approval"](None, None, None, ["status", journal])
            self.assertEqual(status.account, "samuel-direct-stage-2835")
        self.github.return_value = {"status": "diverged"}
        with self.assertRaises(ValueError):
            self.qualify(self.entries)
        self.argv[1] = source
        self.github.reset_mock()
        with self.assertRaises(ValueError):
            self.qualify(self.entries)
        self.github.assert_not_called()

    def test_requires_exact_sequence(self):
        for i in range(len(self.entries)):
            for change in (None,dict(source="f"*40),dict(target="wrong"),dict(proof_sha256="wrong")):
                rows=self.entries.copy()
                if change:
                    rows[i]=dict(rows[i],**change)
                else:
                    del rows[i]
                with self.subTest(i=i,change=change), self.assertRaises(ValueError):
                    self.qualify(rows)
        for change in (dict(exit=False),dict(exit=1),dict(result="failed"),dict(job="other"),
                       dict(retry_of="stage-2835-boot"),dict(staff_subject="different")):
            with self.assertRaises(ValueError):
                self.qualify(self.entries[:-1]+[dict(self.entries[-1],**change)])
        with self.assertRaises(ValueError):
            self.qualify(self.entries+[self.entries[-1]])
        self.github.assert_not_called()

    def test_web_requires_installed_inputs(self):
        job_type = runpy.run_path(str(FILES / "platform-job-context"))["Job"]
        job = job_type.__new__(job_type)
        job.owner, job.sha = "/installed/platform-role-direct", self.argv[1]
        job.authority = {"kind": "installed"}
        job.owner_args = ["stage-standard", job.sha, "stage-2835-standard"]
        job._policy(["staff-stage-inputs"], {})
        with self.assertRaises(ValueError):
            job._policy(["apply","tofu/customers"], {})
        job.owner_args = ["stage-inspect", job.sha, "stage-2835-inspect"]
        job._policy(["staff-stage-inputs"], {})
        for args in (["staff-stage-check"], ["staff-stage-check", "extra"]):
            with self.assertRaises(ValueError):
                job._policy(args, {})
        job.owner_args = self.argv
        with self.assertRaises(ValueError):
            job._policy(["staff-stage-check"], {})
        command = (FILES/"platform-tofu").read_text().split("  staff-stage-check)")[1].split(";;")[0]
        self.assertNotIn("build_service_token",command)
        self.assertIn("--check-only",command)
        customer = Mock()
        customer.keycloak_box_users.return_value = dict(users=[],administrators=["admin@example.invalid"])
        with redirect_stdout(io.StringIO()):
            stage["check_browser_membership"](customer)
        customer.ssh_env.assert_not_called()

    def test_resume_only_uses_fixed_installed_inputs(self):
        native = runpy.run_path(str(FILES / "platform-ordinary-provider"))["native_admission"]
        job_type = runpy.run_path(str(FILES / "platform-job-context"))["Job"]
        job = job_type.__new__(job_type)
        job.owner, job.sha = "/installed/platform-role-direct", self.argv[1]
        job.authority = {"kind": "installed"}
        job.owner_args = self.argv
        with patch.dict(native.__globals__, load=Mock(), root_file=Mock(side_effect=ValueError("check owner"))):
            with self.assertRaisesRegex(ValueError, "check owner"):
                native(self.argv, direct_role=True)
            job._policy(["staff-stage-inputs"], {})
            with self.assertRaises(ValueError):
                job._policy(["staff-stage-inputs", "extra"], {})
            for args in (self.argv+["extra"], self.argv[:2]+["stage-2835-part1"],
                         ["stage-launch", self.argv[1], "stage-2835-launch"], ["stage-resume", self.argv[1], "stage-2835-resume"], ["stage-boot", self.argv[1], "stage-2835-boot"], self.argv[:2]+["stage-2835-boot"],
                         ["stage-restore", *self.argv[1:]], ["stage-service", "abc", self.argv[2]]):
                job.owner_args = args
                with self.assertRaises(ValueError):
                    self.direct["parse_request"](args)
                with self.assertRaisesRegex(ValueError, "invalid fixed direct role"):
                    native(args, direct_role=True)
                with self.assertRaises(ValueError):
                    job._policy(["staff-stage-inputs"], {})
            job.owner_args = self.argv
            job.authority = {"kind": "console-release"}
            with self.assertRaises(ValueError):
                job._policy(["staff-stage-inputs"], {})


class BootRuntime(unittest.TestCase):
    def setUp(self):
        self.scope = {}
        exec(stage["boot_script"](FILES).removesuffix("main()\n"),self.scope)

    def test_previous_must_be_off(self):
        from types import SimpleNamespace
        scope = self.scope
        account = SimpleNamespace(pw_uid=90,pw_dir="/var/lib/private-2835",pw_shell="/usr/sbin/nologin")
        with patch("pwd.getpwnam",return_value=account), patch("subprocess.run") as procs:
            for state,pid,rc in [(b"active",b"0",1),(b"inactive",b"7",1),
                                 (b"inactive",b"0",0),(b"failed",b"0",2)]:
                procs.return_value.returncode=rc
                scope["checked"]=Mock(side_effect=[state,pid])
                with self.assertRaises(ValueError):
                    scope["preflight"]()
            procs.return_value.returncode=1
            second = SimpleNamespace(pw_uid=91,pw_dir="/var/lib/resume-2835",pw_shell="/usr/sbin/nologin")
            scope["checked"]=Mock(side_effect=[b"inactive",b"0",b"active"])
            with self.assertRaises(ValueError):
                scope["preflight"]()
            scope["checked"]=Mock(side_effect=[b"inactive",b"0",b"failed",b"0"])
            with patch("pwd.getpwnam",side_effect=[account,second]):
                scope["preflight"]()
            self.assertEqual(scope["classify"](b"sqlite text not public"),b"database")
            self.assertEqual(scope["classify"](b"unrecognized private detail"),b"startup")

    def test_phase_order(self):
        scope = self.scope
        events = []
        scope.update(separate_machine=lambda *_:events.append("machine"),inspect=lambda _:events.append("inventory"),
                     repair=lambda *_:events.append("links") or 6,
                     configure=lambda _:events.append("config"))
        with patch("socket.if_nameindex",return_value=[(1,"lo")]),redirect_stdout(io.StringIO()):
            scope["stage_copy"]()
        self.assertEqual(events,["inventory","links","machine","config"])
        with patch("socket.if_nameindex",return_value=[(1,"lo"),(2,"eth0")]),self.assertRaises(ValueError):
            scope["stage_copy"]()

    def test_machine_store_kept_whole_without_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            state = home/"copy"
            (state/"state").mkdir(parents=True)
            retained = home/"retained-machine"
            for name in ("openclaw.sqlite", "openclaw.sqlite-wal"):
                (state/"state"/name).write_text(name)
            self.scope["separate_machine"](state, retained)
            self.assertEqual(list((state/"state").iterdir()), [])
            for name in ("openclaw.sqlite", "openclaw.sqlite-wal"):
                self.assertEqual((retained/name).read_text(), name)
            (state/"state/openclaw.sqlite").touch()
            with self.assertRaises(ValueError):
                self.scope["separate_machine"](state, retained)

    def test_history_must_survive_startup(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp).resolve()
            agent = state/"agents/example/agent/openclaw-agent.sqlite"
            agent.parent.mkdir(parents=True)
            for path, tables in [(state/"lcm.db", ("conversations","messages","summaries")),
                                 (agent, ("transcript_events","session_transcript_archives",
                                          "session_transcript_cold_archives","memory_index_chunks"))]:
                db = sqlite3.connect(path)
                for name in tables:
                    db.execute("CREATE TABLE "+name+"(id INTEGER)")
                    db.execute("INSERT INTO "+name+" VALUES (1)")
                db.commit()
                db.close()
            self.scope["verify_history"](state,"example")
            db = sqlite3.connect(agent)
            db.execute("DELETE FROM memory_index_chunks")
            db.commit()
            db.close()
            with self.assertRaises(ValueError):
                self.scope["verify_history"](state,"example")

    def test_private_config(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            (state/"agents/other").mkdir(parents=True)
            cli = state/"agents/example/agent/codex-home"
            cli.mkdir(parents=True)
            (cli/"thread_history_1.sqlite").touch()
            self.assertEqual(self.scope["configure"](state), "example")
            config = json.loads((state/"openclaw.json").read_text())
            self.assertFalse(config["cron"]["enabled"])
            self.assertEqual(config["channels"],{})
            self.assertEqual(config["gateway"]["bind"],"loopback")
            self.assertEqual(config["gateway"]["auth"]["mode"],"token")
            primary, = [entry for entry in config["agents"]["list"] if entry["default"]]
            self.assertEqual(primary["agentDir"],str(cli.parent))
            with self.assertRaises(FileExistsError):
                self.scope["configure"](state)

    def test_confirm_or_stop(self):
        props = b"ActiveState=active\nPrivateNetwork=yes\nSubState=running\n"
        for response in (b"confirmed\n", b"", b"bad\n"):
            check = Mock(side_effect=[b"",props,OSError() if not response else b"rpc",b"",b"inactive"])
            self.scope["checked"] = check
            with patch("sys.stdin", Mock(buffer=io.BytesIO(response))), patch("signal.signal"), \
                    patch("select.select", return_value=([1],[],[])), redirect_stdout(io.StringIO()) as out:
                if response == b"confirmed\n":
                    self.scope["confirm_start"](["systemd-run"],["python3"])
                    self.assertEqual(out.getvalue().strip(),stage["READY"])
                    self.assertEqual(check.call_count,2)
                else:
                    with self.assertRaises(ValueError):
                        self.scope["confirm_start"](["systemd-run"],["python3"])
                    self.assertEqual(check.call_args_list[3].args,("systemctl","stop",self.scope["UNIT"]))
                self.assertIn("--property=PrivateNetwork=yes",check.call_args_list[0].args)

    def test_machine_owned_agent_list(self):
        with tempfile.TemporaryDirectory() as folder:
            state=Path(folder).resolve()
            marker=Path("agent/codex-home/thread_history_1.sqlite")
            primary=state/"agents/example"/marker
            primary.parent.mkdir(parents=True)
            primary.touch()
            gateway={"bind":"loopback","port":int(self.scope["PORT"]),"auth":{"mode":"token"}}
            cfg={"gateway":gateway,"cron":{"enabled":False},"channels":{}}
            path=state/"openclaw.json"
            with patch.dict(self.scope,STATE=state),patch("socket.if_nameindex",return_value=[(1,"lo")]):
                path.write_text(json.dumps(cfg))
                self.assertEqual(self.scope["service_primary"](),"example")
                for change in [dict(channels={"chat":{}}),dict(gateway=dict(gateway,bind="lan"))]:
                    path.write_text(json.dumps(dict(cfg,**change)))
                    with self.assertRaises(ValueError):
                        self.scope["service_primary"]()
                path.write_text(json.dumps(cfg))
                duplicate=state/"agents/other"/marker
                duplicate.parent.mkdir(parents=True)
                duplicate.touch()
                with self.assertRaises(ValueError):
                    self.scope["service_primary"]()

    def test_persistence_and_failed_ack(self):
        scope = self.scope
        exec((FILES/"stage-service.py").read_text(),scope)
        for confirmed in (True,False):
            with tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp)
                unit=base/scope["DURABLE"]
                link=base/"link"
                commands=[]
                def checked(*args,**kwargs):
                    commands.append(args)
                    if "FragmentPath" in args:
                        return bytes(unit)
                    if "enable" in args:
                        link.symlink_to(unit)
                    if "is-enabled" in args:
                        return b"enabled"
                    if "ActiveState" in args:
                        return b"inactive"
                    if "get-default" in args:
                        return b"multi-user.target"
                    if "LoadState" in args:
                        return b"not-found"
                    return b""
                with patch.dict(scope, FRAGMENT=unit,HELPER=base/"helper",LINK=link,
                                current_launch=Mock(return_value=9),checked=checked), \
                        patch("socket.gethostname",return_value="prod-gw-brtnrg-01"),patch("os.geteuid",return_value=0), \
                        patch("select.select",return_value=([1],[],[])),redirect_stdout(io.StringIO()), \
                        patch("sys.stdin",Mock(buffer=io.BytesIO(b"confirmed\n" if confirmed else b""))):
                    if confirmed:
                        scope["persist"]("fixture")
                        self.assertEqual(link.resolve(),unit)
                        self.assertIn("ConditionPathExists=!/run/stage-2835-launch.py",unit.read_text())
                        self.assertIn("PrivateNetwork=yes",unit.read_text())
                        with self.assertRaises(ValueError):
                            scope["persist"]("occupied")
                    else:
                        with self.assertRaises(ValueError):
                            scope["persist"]("fixture")
                        self.assertEqual(list(base.iterdir()),[])
                self.assertFalse(any(arg in ("start","restart","stop","--now") for cmd in commands for arg in cmd))

    def test_script_transport(self):
        from unittest.mock import MagicMock
        import shlex
        customer = Mock(ROBOFORGE_SSH_ARGS="-o StrictHostKeyChecking=yes", DEPLOY_KEY="fixture")
        meta = stage["binding"](fixture()[0])
        customer.bounded_observation.return_value = (stage["HOST"]+"\n"+meta["server"]+"\n").encode()
        peer = MagicMock()
        peer.wait.return_value = 0
        peer.stdout.read.return_value = b""
        with patch("subprocess.Popen") as launch, patch.dict(stage["private_start"].__globals__,
                receive=Mock(side_effect=[b"Verified active private service.",
                    b"Automatic private startup enabled. Existing writer unchanged."])), \
                redirect_stdout(io.StringIO()):
            launch.return_value.__enter__.return_value=peer
            stage["private_start"](customer,meta,{},FILES)
        first, second = peer.stdin.write.call_args_list
        entry = first.args[0]
        self.assertEqual(second.args[0],b"confirmed\n")
        compile(entry,"<boot-entry>","exec")
        loader = shlex.split(launch.call_args.args[0][-1])[-1]
        self.assertIn(hashlib.sha256(entry).hexdigest(),loader)
        with patch("sys.stdin",Mock(buffer=io.BytesIO(entry[:-1]))), self.assertRaises(SystemExit):
            exec(loader,{})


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


class StageProjectTest(unittest.TestCase):
    def setUp(self):
        self.module = runpy.run_path(str(FILES/"stage-project.py"))
        self.repair = self.module["repair"]
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        home = Path(folder.name).resolve()
        self.dest = home/"dependency"
        self.state = home/"state"
        self.flow = self.state/"projects/fixture/flow"
        self.vendor = self.flow/"vendor/openclaw"
        self.vendor.mkdir(parents=True)
        self.links = self.flow/".agents/skills"
        self.links.mkdir(parents=True)
        for name in self.module["PROJECT_SKILLS"]:
            skill = self.dest/".agents/skills"/name
            skill.mkdir(parents=True)
            (skill/"SKILL.md").write_text(name)
            (self.links/name).symlink_to("../../vendor/openclaw/.agents/skills/" + name)
        digest = self.module["_project_digest"](self.dest/".agents")
        self.receipt = patch.dict(self.repair.__globals__, PROJECT_DIGEST=digest)
        self.receipt.start()
        self.addCleanup(self.receipt.stop)

    def test_offline_placement_never_runs_restored_project(self):
        config = self.flow/".git/config"
        config.parent.mkdir()
        config.write_text("unusable project config")
        with patch("subprocess.Popen", side_effect=AssertionError):
            self.assertEqual(self.repair(self.state, self.dest), 6)
        self.assertEqual(config.read_text(), "unusable project config")
        self.assertFalse((self.vendor/".git").exists())
        for link in self.links.iterdir():
            self.assertTrue(link.is_symlink())
            self.assertEqual((link/"SKILL.md").read_text(), link.name)

    def test_reject_changed_dependency_and_redirected_link_before_placement(self):
        file = self.dest/".agents/skills/test-audit/SKILL.md"
        file.write_text("other")
        with self.assertRaises(ValueError):
            self.repair(self.state, self.dest)
        file.write_text("test-audit")
        link = self.links/"test-audit"
        link.unlink()
        link.symlink_to("../../vendor/openclaw/.agents/skills/proof-video")
        with self.assertRaises(ValueError):
            self.repair(self.state, self.dest)
        self.assertFalse(any(self.vendor.iterdir()))

    def test_reject_occupied_or_symlinked_vendor(self):
        (self.vendor/"existing").touch()
        with self.assertRaises(ValueError):
            self.repair(self.state, self.dest)
        old = self.vendor.with_name("old")
        self.vendor.rename(old)
        self.vendor.symlink_to(old)
        with self.assertRaises(ValueError):
            self.repair(self.state, self.dest)
        self.assertTrue((old/"existing").exists())

    def test_fetch_is_isolated_and_rejects_other_revision(self):
        dest = self.dest.with_name("empty")
        dest.mkdir()
        with patch("subprocess.check_output", return_value=b"0"*40) as git:
            with self.assertRaises(ValueError):
                self.module["prepare"](dest)
        self.assertFalse(any(dest.iterdir()))
        for call in git.call_args_list:
            self.assertEqual(Path(call.kwargs["cwd"]).parent, dest)
            env = call.kwargs["env"]
            self.assertEqual(env["HOME"], call.kwargs["cwd"])
            self.assertEqual(env["GIT_CONFIG_GLOBAL"], "/dev/null")
            self.assertEqual(env["GIT_CONFIG_NOSYSTEM"], "1")
            self.assertEqual(env["GIT_ALLOW_PROTOCOL"], "https")
            self.assertIn("core.hooksPath=/dev/null", call.args[0])
        self.assertEqual(git.call_args_list[1].args[0][-1], "https://github.com/openclaw/openclaw.git")
        self.assertEqual(git.call_args_list[2].args[0][-1], self.module["PROJECT_PIN"])


if __name__ == "__main__":
    unittest.main()
