"""Linux descriptor collisions using a disposable child and local pidfds."""
import os
import unittest
from stage_slots import reserve
from stage_ipc import Party, Pins


class TestSlots(unittest.TestCase):
    def exercise(self, unknown):
        child = os.fork()
        if child:
            self.assertEqual(os.waitpid(child, 0)[1], 0)
            return
        try:
            os.closerange(3, 1024)
            if unknown:
                os.dup2(0, 8)
            pid = os.getpid()
            people = [Party(pid,0,0,os.pidfd_open(pid)) for _ in range(7)]
            pins = Pins(*people[3:], None, None, 0)
            r,w = os.pipe()
            try:
                p, linode, launcher, watchdog, pipe = reserve(pins,*people[:3],w)
            except RuntimeError:
                if unknown and os.path.samestat(os.fstat(8), os.fstat(0)):
                    os._exit(0)
                raise
            if unknown:
                os._exit(1)
            for party in (linode, launcher, watchdog, p.watch, p.owner, p.broker, p.issuer):
                party.alive()
                self.assertGreaterEqual(party.pidfd, 10)
            for fd in (7,8,9):
                self.assertTrue(os.path.samestat(os.fstat(fd),os.stat("/dev/null")))
                self.assertFalse(os.get_inheritable(fd))
            os.write(pipe,b"x")
            self.assertEqual(os.read(r,1),b"x")
            os._exit(0)
        finally:
            os._exit(1)

    def test_collision(self):
        self.exercise(False)

    def test_unknown(self):
        self.exercise(True)


if __name__ == "__main__":
    unittest.main()
