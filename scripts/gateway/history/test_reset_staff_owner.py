import unittest
from unittest.mock import Mock, patch
from reset_staff_owner import read_identity, TARGETS, enroll
from reset_types import Refused, HOST

class Identity(unittest.TestCase):
    def setUp(self):
        self.o=o=Mock()
        self.member="10000000-0000-0000-0000-000000000001"
        o.locked.return_value=True
        o.verified_installed_source.return_value="1"*40
        o.installed_journal.return_value="shared-101-install-01"
        evidence=dict(staff_subject=self.member,source="1"*40,journal="shared-101-install-01",
                      target=HOST,proof_sha256="2"*64,job="00000000-0000-0000-0000-000000000002")
        o.verified_direct_entries.return_value=[dict(evidence,event="start"),dict(evidence,event="end",exit=0,result="done")]
        def row(address,**kw):
            kw.update(realm_id="staff")
            return dict(address=address,mode="managed",change=dict(before=kw,after=kw,actions=["no-op"]))
        o.refresh_history.return_value=(0,dict(resource_changes=[
            row('keycloak_user.staff["samuel"]',enabled=True,username="samuel",id=self.member),
            row(TARGETS[0],client_id="openbao-gateway-history",id="client"),
            row(TARGETS[4],client_id="client",claim_name="gateway_history_holder",claim_value=self.member)]))
        checker=patch("reset_staff_owner.verify_private_plan",return_value="no-op")
        self.check=checker.start()
        self.addCleanup(checker.stop)

    def test_identity(self):
        self.assertEqual(read_identity(self.o),self.member)
        self.o.refresh_history.assert_called_once_with("1"*40,TARGETS)
        self.check.assert_called_once_with(self.o.refresh_history.return_value[1])
        self.assertEqual(len(set(TARGETS)),6)

    def test_no_changes(self):
        admin=Mock()
        for result in ("create","delete","absent",None):
            self.check.return_value=result
            with self.assertRaises(Refused):read_identity(self.o)
        self.assertFalse(admin.mock_calls)

    def test_wrong_shelf(self):
        self.o.verified_installed_source.side_effect=["1"*40,"f"*40]
        with self.assertRaises(Refused):read_identity(self.o)

    def test_plan_status(self):
        for status in (1,2,False,None):
            self.o.refresh_history.return_value=(status,{})
            with self.assertRaises(Refused):read_identity(self.o)
        self.check.assert_not_called()

    @unittest.skipUnless(__import__('sys').platform=='linux' and __import__('os').geteuid()==0,'Linux owner')
    def test_window(self):
        import tempfile, os, fcntl
        from unittest.mock import patch
        role=self.o.role
        role.TOOLS_LOCK,role.ROLE_LOCK='tools','role'
        def acquire(name,wait):
            self.assertEqual(wait,0)
            fd=os.open(os.path.join(role.LOCK_DIR,name+'.lock'),os.O_RDWR|os.O_CREAT,0o600)
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            return fd
        role.host_lock.side_effect=acquire
        admin=Mock()
        with tempfile.TemporaryDirectory() as role.LOCK_DIR:
            with patch('reset_staff_owner._enroll') as call:
                def body(window,client):
                    self.assertEqual(read_identity(window),self.member)
                    for name in ('openbao','staff-keycloak','tools','role'):
                        with open(os.path.join(role.LOCK_DIR,name+'.lock')) as contender:
                            with self.assertRaises(BlockingIOError):
                                fcntl.flock(contender,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    return True
                call.side_effect=body
                self.assertTrue(enroll(self.o,admin))
                for index in range(4):
                    def drop(window,client):
                        fcntl.flock(window.files[index][0],fcntl.LOCK_UN)
                    call.side_effect=drop
                    with self.assertRaises(Refused):enroll(self.o,admin)
                def change(window,client):
                    self.o.verified_direct_entries.return_value[1]['exit']=1
                call.side_effect=change
                with self.assertRaises(Refused):enroll(self.o,admin)
                call.reset_mock()
                self.o.installed_journal.return_value='shared-101-install-02'
                with self.assertRaises(Refused):enroll(self.o,admin)
                call.assert_not_called()
        self.assertFalse(admin.mock_calls)


class PlanCheck(unittest.TestCase):
    def test_exact_checker(self):
        from reset_staff_owner import verify_private_plan
        with self.assertRaisesRegex(Refused, "refresh not verified"):
            verify_private_plan({})

    def test_read_only_argv(self):
        from reset_staff_owner import verify_private_plan
        with patch("reset_staff_owner.subprocess.run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = b"no-op\n"
            self.assertEqual(verify_private_plan({}), "no-op")
            self.assertEqual(run.call_args.args[0][-7:], ["check", *("-target="+x for x in TARGETS)])
            for result in (b"create\n", b"delete\n", b"no-op\ntrailing"):
                run.return_value.stdout = result
                with self.assertRaises(Refused):
                    verify_private_plan({})
