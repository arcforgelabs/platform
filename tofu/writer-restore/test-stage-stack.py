"""Isolated temporary lock files only. Never open the gateway's lock path."""
import fcntl
import os
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest
import stage_stack as stack


class Test(unittest.TestCase):
    def test_locks(self):
        with tempfile.TemporaryDirectory() as tmp:
            child = os.fork()
            if child:
                self.assertEqual(os.waitpid(child, 0), (child, 0))
                return
            try:
                root = Path(tmp)
                dummy = os.open("/dev/null", os.O_RDONLY)
                for fd in (7,8,9):
                    os.dup2(dummy,fd,inheritable=False)
                with patch.object(stack.native, "LOCK", root / "writer-restore.lock"), \
                        patch.object(stack.unit, "_trusted"), patch.object(stack.os,"getgroups",return_value=[]), \
                        patch.object(stack, "_quiet") as quiet:
                    def exclusive(name):
                        with (root / name).open("ab") as file:
                            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    root.chmod(0o755)
                    with self.assertRaises(RuntimeError), stack.held():
                        self.fail("readable directory accepted")
                    self.assertFalse(list(root.iterdir()))
                    root.chmod(0o700)
                    with stack.held() as current:
                        self.assertEqual(stack.native.locked(), current)
                        exclusive("gateway-role.intent")
                        for name in ("gateway-role.lock", "writer-restore.lock"):
                            with self.assertRaises(BlockingIOError):
                                exclusive(name)
                    quiet.side_effect = RuntimeError()
                    with self.assertRaises(RuntimeError), stack.held():
                        self.fail("active apply accepted")
                    for name in ("gateway-role.intent", "gateway-role.lock", "writer-restore.lock"):
                        exclusive(name)
                        with (root / name).open("ab") as file:
                            fcntl.flock(file,fcntl.LOCK_EX)
                            with self.assertRaises(BlockingIOError), stack.held():
                                self.fail("busy lock accepted")
                    self.assertTrue(os.path.samestat(os.stat("/dev/null"),os.fstat(9)))
                os._exit(0)
            except BaseException:
                os._exit(1)


if __name__ == "__main__":
    unittest.main()
