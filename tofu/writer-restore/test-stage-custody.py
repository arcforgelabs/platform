"""Linux socket boundary. Synthetic capability only, no storage or network access."""
from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import select
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import stage_custody as bridge
import stage_owner as owner


class Boundary(unittest.TestCase):
    def setUp(self):
        now = int(time.time())
        self.window = bridge.Window("d"*40,"e"*64,65534,now-1,now+60)
        self.attempt = owner.Attempt(self.window.source,self.window.digest,owner.delivery.HOST,
                                     owner.delivery.PREFIX+self.window.digest+".json","f"*64)
        self.path = b"\0stage-fixture-"+secrets.token_hex(12).encode()
        self.events, self.sender = os.pipe()
        self.addCleanup(os.close,self.events)
        self.addCleanup(os.close,self.sender)
        self.fence, self.issuer, self.observer = Mock(),Mock(),Mock()
        self.fence.reserve.return_value = self.fence.exclusive.return_value = True
        self.issuer.current.return_value = self.observer.verified.return_value = True
        self.issuer.credentials.side_effect = self.credentials
        self.enterContext(patch.multiple(owner,SOURCE=self.window.source,DIGEST=self.window.digest,
                                         AUTHORITY=None,RETIREMENT=None,PRIVATE_PLAN=Mock()))
        self.bridge = bridge.Authority(self.window,self.path,self.fence,self.issuer)

    @contextmanager
    def credentials(self, attempt):
        os.write(self.sender,b"I")
        delivery = owner.delivery
        yield bridge.Grant(attempt,self.window.end,
            delivery.Session(attempt.path,delivery.WRITE,self.window.end,"a"*32,"b"*64,"c"*32),
            delivery.Session(attempt.path,delivery.READ,self.window.end,"d"*32,"e"*64,"f"*32))

    def expect(self, expected):
        for char in expected:
            self.assertTrue(select.select([self.events],[],[],5)[0])
            self.assertEqual(os.read(self.events,1),bytes([char]))

    def launch(self,deny=False,drop=False):
        def event(char):
            os.write(self.sender,char)
            return True
        pid = os.fork()
        if pid==0:
            try:
                os.setgroups([])
                os.setgid(65534)
                os.setuid(self.window.uid)
                guard = Mock()
                guard.arm.side_effect = lambda attempt,end:event(b"A") and not deny
                guard.armed.return_value = True
                guard.retire.side_effect = lambda attempt:event(b"R")
                with bridge.channel() as sock:
                    sock.bind(self.path)
                    sock.listen(1)
                    sock.settimeout(5)
                    event(b"L")
                    try:
                        conn = sock.accept()[0]
                        if drop:
                            with conn:
                                row = bridge.receive(conn,bridge.peer(conn))
                                bridge.send(conn,dict(armed=row["pin"]))
                            event(b"D")
                        else:
                            bridge.serve(conn,self.window,guard)
                    except RuntimeError:
                        if not deny:
                            raise
            except BaseException:
                os._exit(2)
            os._exit(0)
        self.addCleanup(lambda:self.assertEqual(os.waitpid(pid,0)[1],0))
        self.expect(b"L")

    @unittest.skipUnless(os.getuid()==0,"run in isolated Linux root fixture")
    def test_disconnect_immediately_after_arm(self):
        self.launch(drop=True)
        self.bridge.reserve(self.attempt)
        original = bridge.receive
        def received(conn,who):
            row = original(conn,who)
            self.expect(b"D")
            return row
        with patch.object(bridge,"receive",received), self.assertRaises((OSError,RuntimeError)):
            with self.bridge.credentials(self.attempt):
                self.fail("issued after peer closed")
        self.issuer.credentials.assert_not_called()

    @unittest.skipUnless(os.getuid()==0,"run in isolated Linux root fixture")
    def test_one_window_never_reopens(self):
        self.launch()
        self.bridge.reserve(self.attempt)
        with self.bridge.credentials(self.attempt) as pair:
            self.assertEqual(len(pair),2)
            self.assertTrue(self.bridge.exclusive(self.attempt))
        self.expect(b"AIR")
        with self.assertRaises(RuntimeError), self.bridge.credentials(self.attempt):
            self.fail("duplicate credentials")
        self.issuer.credentials.assert_called_once_with(self.attempt)

    @unittest.skipUnless(os.getuid()==0,"run in isolated Linux root fixture")
    def test_death_without_exit_handlers(self):
        self.launch()
        child = os.fork()
        if child==0:
            try:
                self.bridge.reserve(self.attempt)
                with self.bridge.credentials(self.attempt):
                    os._exit(0)
            except BaseException:
                os._exit(1)
        self.assertEqual(os.waitpid(child,0)[1],0)
        self.expect(b"AIR")

    @unittest.skipUnless(os.getuid()==0,"run in isolated Linux root fixture")
    def test_unarmed_never_issues(self):
        self.launch(deny=True)
        self.bridge.reserve(self.attempt)
        with self.assertRaises(Exception),self.bridge.credentials(self.attempt):
            self.fail("credential issued")
        self.issuer.credentials.assert_not_called()
        self.expect(b"AR")

    @unittest.skipUnless(os.getuid()==0,"run in isolated Linux root fixture")
    def test_lost_issue_still_requires_independent_proof(self):
        self.launch()
        self.issuer.credentials.side_effect = TimeoutError()
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.object(owner,"ROOT",root), patch.object(owner,"_directory"), self.assertRaises(RuntimeError):
            bridge.deliver(self.window,self.path,self.fence,self.issuer,self.observer)
        self.expect(b"AR")
        self.observer.verified.assert_called_once_with(self.fence.reserve.call_args.args[0])
        self.assertEqual({p.name for p in root.iterdir()},{"intent","credentials-retired"})

    def test_wrong_object_refused(self):
        with self.assertRaises(RuntimeError):
            self.window.check(owner.Attempt(self.attempt.source,self.attempt.digest,
                                          self.attempt.host,"/state",self.attempt.nonce))


if __name__=="__main__":
    unittest.main()
