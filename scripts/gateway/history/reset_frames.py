"""Version 1 digests over an already authenticated, exclusive binary stream.

No network listener. Frames are evidence only. Channel loss is terminal.
The owner must independently verify all observations before advancing.
"""
import struct
from reset_types import canonical, digest, exact, hex_id, require

STEPS = (
    ("hello", "inventory reviewed_names backup extra policy"),
    ("ready", "writer refs rules exclusive"),
    ("permit", "claim expires"),
    ("restricted", "rules refs"),
    ("proceed", "claim"),
    ("published", "refs receipt"),
    ("checked", "claim"),
    ("restored", "rules refs receipt"),
    ("closed", "claim"),
)


def take(reader, size):
    result = bytearray()
    while len(result) < size:
        part = reader.read(size-len(result))
        require(type(part) is bytes and 0 < len(part) <= size-len(result), "interrupted frame")
        result.extend(part)
    return bytes(result)


class Frames:
    def __init__(self, manifest, nonce):
        hex_id(manifest,64)
        hex_id(nonce,64)
        self.binding, self.nonce = manifest, nonce
        self.seq, self.previous, self.stopped = 0, "0"*64, False

    def _frame(self, phase, body):
        require(self.seq < len(STEPS) and STEPS[self.seq][0] == phase, "unexpected phase")
        exact(body, STEPS[self.seq][1])
        for key, value in body.items():
            if key == "expires":
                require(type(value) is int and value > 0, "expiry")
            else:
                hex_id(value,64)
        return canonical(dict(version=1,seq=self.seq,phase=phase,nonce=self.nonce,
                              manifest=self.binding,previous=self.previous,body=body))

    def exchange(self, stream, phase, expected):
        require(not self.stopped, "channel closed")
        self.stopped = True
        payload = self._frame(phase,expected)
        require(0 < len(payload) <= 1048576, "frame length")
        if self.seq % 2:
            size, = struct.unpack(">I",take(stream,4))
            require(size==len(payload) and take(stream,size)==payload, "observation mismatch")
        else:
            frame = struct.pack(">I",len(payload))+payload
            require(stream.write(frame)==len(frame), "incomplete delivery")
            stream.flush()
        self.previous = digest(payload)
        self.seq += 1
        self.stopped = self.seq == len(STEPS)
        return self.previous
