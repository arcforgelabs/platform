from threading import Thread
import subprocess
import unittest
import test_channel
from listener import Listener

class Roundtrip(unittest.TestCase):
    def test_local(self):
        link = test_channel.Link()
        self.addCleanup(link.doCleanups)
        link.setUp()
        with Listener(link.server,lambda data:data[::-1],port=0) as server:
            def exchange(frame):
                return subprocess.run(["node","loopback.mjs",str(server.server_port)],input=frame,
                    stdout=subprocess.PIPE,timeout=15,check=True).stdout
            t=Thread(target=lambda:[server.handle_request() for _ in range(3)])
            t.start()
            try:
                for sample in [b"sample",b"private fixture"*65536]:
                    self.assertEqual(link.client.call(sample,exchange),sample[::-1])
            finally:
                t.join(5)
            self.assertFalse(t.is_alive())

if __name__=="__main__": unittest.main()
