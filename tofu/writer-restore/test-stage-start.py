"""No manager, Staff session or privilege changes."""
from dataclasses import replace
import time
import unittest

from stage_owner import Attempt, delivery
from stage_start import Window, record, _parse


class Start(unittest.TestCase):
    def test_only_exact_fresh_reservation(self):
        now = int(time.time())
        w = Window("a"*40, "b"*64, 1024, now, now+1200)
        a = Attempt(w.source, w.digest, delivery.HOST, delivery.PREFIX+w.digest+".json", "c"*64)
        issued = time.monotonic_ns()
        data = record(w, a, issued)
        self.assertEqual(_parse(data, w.source, w.digest, w.uid), (w, a))
        for other in (data+b" ", data.replace(b"c"*64, b"d"*64),
                      record(w, a, issued-21_000_000_000), record(w, a, issued+60_000_000_000)):
            with self.assertRaises(RuntimeError):
                _parse(other, w.source, w.digest, w.uid)
        for other in (replace(w, source="d"*40), replace(w, digest="e"*64), replace(w, uid=2048)):
            with self.assertRaises(RuntimeError):
                _parse(data, other.source, other.digest, other.uid)


if __name__ == "__main__":
    unittest.main()
