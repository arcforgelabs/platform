"""Synthetic, two processes, real credential-bearing packets. No production accounts."""
from contextlib import contextmanager
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from threading import Lock
import os
import unittest

import fence_socket as wire
import host_registry as reg
import host_registry_authority as auth


@contextmanager
def channel(path, server, pins, enroll):
    with patch.object(auth, "_identity", side_effect=lambda sock, server:wire.peer(sock)), wire.channel() as listener:
        listener.bind(str(path))
        listener.listen(1)
        pid = os.fork()
        if not pid:
            try:
                listener.close()
                with wire.channel() as sock:
                    sock.connect(str(path))
                    auth.serve(sock, server, pins, enroll=enroll)
                os._exit(0)
            except BaseException:
                os._exit(1)
        try:
            listener.settimeout(3)
            sock, _ = listener.accept()
            with sock:
                yield sock
        finally:
            status = os.waitpid(pid,0)
            path.unlink()
            assert status == (pid,0)


class Test(unittest.TestCase):
    def test_google(self):
        fixture = import_module("test-host-google").Test()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        with TemporaryDirectory() as tmp, TemporaryDirectory() as dest:
            server, root = Path(tmp), Path(dest)
            sockpath = root/"handoff"
            dispatch = root/"client"
            dispatch.mkdir(mode=0o700)
            blob = (fixture.path/"signed").read_bytes()
            with channel(sockpath,server,fixture.p,True) as sock, patch.object(reg,"_ONCE",Lock()), \
                 patch.object(reg,"INSTALLATION",auth.Client(sock,dispatch,fixture.p)):
                with reg.reserve() as job:
                    job.install_once(blob[64:],blob[:64])
                self.assertEqual(reg.load(), fixture.row)
            with channel(sockpath,server,fixture.p,False) as sock, \
                 patch.object(reg,"INSTALLATION",auth.Client(sock,dispatch,fixture.p)):
                self.assertEqual(fixture.bind(),(fixture.row["pins"],fixture.row["jobs"]))


if __name__ == "__main__":
    unittest.main()
