"""Private descriptor and spent-claim behavior. No real files or SOPS calls."""
from contextlib import nullcontext
import os
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import stage_unlock as u


class Test(unittest.TestCase):
    def test_single_claim(self):
        pid = os.fork()
        if pid:
            self.assertEqual(os.waitpid(pid, 0), (pid,0))
            return
        try:
            with self.fakes():
                os.dup2(os.open("/dev/null", os.O_RDONLY), 7, inheritable=False)
                def fake(data, fd, timeout, tool):
                    self.assertEqual(self.claims, ["state-read"])
                    os.write(fd,b"a"*64)
                with patch.object(u, "_open_once", side_effect=fake) as opened:
                    with u.unlock(self.execution, "test"):
                        self.assertFalse(os.get_inheritable(7))
                        self.assertEqual(u.native.private(7), "a"*64)
                        with self.assertRaises(OSError):
                            os.write(7, b"x")
                    self.assertTrue(os.path.samestat(os.stat("/dev/null"),os.fstat(7)))
                    with self.assertRaises(FileExistsError), u.unlock(self.execution, "test"):
                        self.fail()
                    opened.assert_called_once()
            os._exit(0)
        except BaseException:
            os._exit(1)

    def fakes(self):
        from contextlib import ExitStack
        self.claims = []
        def claim(directory, name, data):
            if self.claims:
                raise FileExistsError()
            self.claims.append(name)
        attempt = object()
        self.execution = NS(pin="pin", current=lambda _:True, pins=NS(attempt=attempt,
                            deadline_ns=time.monotonic_ns()+10**10,window=NS(end=time.time()+10)))
        owner = NS(journal=NS(records={"plan-claimed","qualified"}),claimed=True,consumed=False,
                   plan=None,attempt=attempt,lock=9,_check=lambda:None)
        s = ExitStack()
        for obj, name, value in [(u.native,"locked",lambda:9), (u.native,"INSTALLATION",owner),
              (u.service,"_claim",claim),(u.service,"_locked",lambda:nullcontext(3)),
              (u.unit,"_absent",lambda p:None),(u,"_ciphertext",lambda:b"fixture"),
              (os,"getgroups",lambda:[])]:
            s.enter_context(patch.object(obj,name,value))
        return s

if __name__ == "__main__":
    unittest.main()
