"""No installed binding, keys or provider commands."""
from unittest.mock import Mock
import stage_process as process
import fcntl
import os
import unittest
from unittest.mock import patch

import stage_execute as execute


class Profile(unittest.TestCase):
    def test_missing_binding(self):
        self.assertIsNone(execute.INSTALLATION)
        with self.assertRaises(RuntimeError):
            execute.Executor()

    def test_residual_child_forces_hold_even_if_drained(self):
        with patch.object(process.deadline, "_empty", side_effect=[False, True]), \
                patch.object(process.deadline, "_read", return_value=b""), \
                patch.object(process.os, "write", return_value=1) as kill:
            with self.assertRaises(RuntimeError):
                process._stop(8, 9, 10)
            kill.assert_called_once_with(9, b"1")

    def test_unreadable_group_still_killed(self):
        with patch.object(process.deadline, "_empty", side_effect=OSError), \
                patch.object(process.os, "write", return_value=1) as kill:
            with self.assertRaises(OSError):
                process._stop(8, 9, 10)
            kill.assert_called_once_with(9, b"1")

    def test_timeout_clears_environment(self):
        reader = Mock(supervised=True, env={"TF_VAR_state_passphrase": "fixture"},
                      limit=execute.time.monotonic()+50)
        with patch.object(process, "invoke", side_effect=TimeoutError) as command:
            with self.assertRaises(TimeoutError):
                execute.native.Reader._run(reader, ["init"])
            self.assertEqual(command.call_args.args[2], {})

    def test_wrong_fd_spends_attempt_before_request(self):
        executor = object.__new__(execute.Executor)
        executor.prepared, executor.spent = True, False
        executor.reader = Mock(fd=10)
        executor.linode = Mock()
        with patch.object(executor, "_current"):
            for fd in (11, 10):
                with self.assertRaises(RuntimeError):
                    executor.execute_once(fd, b"", (), 1)
        executor.linode.apply_once.assert_not_called()

    def test_separate_plan_input(self):
        if os.getuid() != 0:
            self.skipTest("requires isolated root process")
        pid = os.fork()
        if not pid:
            try:
                saved = os.open("/dev/null", os.O_RDONLY)
                os.dup2(saved, 8, inheritable=False)
                fields = {k: "fixture" for k in execute.native.PROFILE}
                raw = execute.native.private
                with patch.object(execute.native, "private",
                                  side_effect=lambda fd: "x"*32 if fd == 7 else raw(fd)):
                    with execute._profile(fields) as env:
                        self.assertEqual(env, dict(fields, TF_VAR_state_passphrase="x"*32))
                        self.assertFalse(os.get_inheritable(8))
                        self.assertTrue(fcntl.fcntl(8, fcntl.F_GET_SEALS) & fcntl.F_SEAL_WRITE)
                        with self.assertRaises(RuntimeError):
                            with execute._profile(fields):
                                self.fail()
                    self.assertFalse(env)
                    self.assertEqual(os.readlink("/proc/self/fd/8"), "/dev/null")
                    with self.assertRaises(RuntimeError):
                        with execute._profile(dict(fields, TF_VAR_linode_token="extra\nSECOND=1")):
                            self.fail()
                os._exit(0)
            except BaseException:
                os._exit(1)
        self.assertEqual(os.waitpid(pid, 0), (pid, 0))


if __name__ == "__main__":
    unittest.main()
