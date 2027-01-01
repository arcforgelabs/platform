import io
import struct
import unittest

from reset_frames import Frames, STEPS
from reset_types import Refused, canonical, digest


class Transport(unittest.TestCase):
    def test_direction_and_linkage(self):
        frames = Frames("b"*64,"a"*64)
        prior = "0"*64
        for seq,(phase,fields) in enumerate(STEPS):
            body = {k: 1000 if k=="expires" else "c"*64 for k in fields.split()}
            raw = canonical(dict(version=1,phase=phase,seq=seq,previous=prior,body=body,
                                 nonce="a"*64,manifest="b"*64))
            packet = struct.pack(">I",len(raw))+raw
            stream = io.BytesIO(packet if seq%2 else b"")
            prior = frames.exchange(stream,phase,body)
            self.assertEqual(stream.getvalue(),packet)
            self.assertEqual(prior,digest(raw))
        self.assertTrue(frames.stopped)

    def test_disconnect(self):
        f = Frames("1"*64,"2"*64)
        f.exchange(io.BytesIO(),"hello",{k:"a"*64 for k in STEPS[0][1].split()})
        with self.assertRaises(Refused):
            f.exchange(io.BytesIO(b"\x00"),"ready",{k:"b"*64 for k in STEPS[1][1].split()})
        self.assertTrue(f.stopped)

    def test_reject_extra(self):
        f = Frames("1"*64,"2"*64)
        with self.assertRaises(Refused):
            f.exchange(io.BytesIO(),"hello",dict(command="unexpected"))
        self.assertTrue(f.stopped)
