"""Local supervisor checks. No host cgroup or installed program is touched."""
import os
import time
import unittest
from unittest.mock import patch

import stage_launch as launch


class Supervision(unittest.TestCase):
    def test_unknown_handle_before_provisioning(self):
        with open(os.devnull, "rb") as extra:
            self.assertIn(extra.fileno(), launch._descriptors())
            with patch.object(launch, "_private"), patch.object(launch, "accounts") as lookup:
                with self.assertRaises(Exception):
                    launch.supervise(None, None, {}, object())
                lookup.assert_not_called()

    def test_abnormal_watcher_exit_never_certifies_shutdown(self):
        for code in (0, 1, 127):
            child = os.fork()
            if not child:
                os._exit(code)
            fd = os.pidfd_open(child)
            try:
                self.assertIs(launch._observe(child, fd, time.monotonic_ns()+5_000_000_000,
                                              time.time()+5), code == 0)
            finally:
                os.close(fd)

    def test_expired_window_never_waits_for_worker(self):
        with patch.object(launch.select, "select") as poll:
            now = time.monotonic_ns()
            self.assertFalse(launch._observe(0, -1, now-1, time.time()+1))
            self.assertFalse(launch._observe(0, -1, now+1_000_000_000, time.time()-1))
            poll.assert_not_called()


if __name__ == "__main__":
    unittest.main()
