"""Offline workstation sender tests. No SSH, live files or credentials."""
from contextlib import redirect_stdout
import hashlib
import io
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch


sender = runpy.run_path(str(Path(__file__).with_name("stage-file.py")))
send, upload = sender["send"], sender["upload"]


class SenderTest(unittest.TestCase):
    def test_drain_after_gateway_timeout(self):
        receipt = b"Offline only. Counts for comparison, not permission to switch:" + b" 1"*14
        stream = io.BytesIO(b"z"*65536 + b"\n" + receipt + b"\n")
        receipts = []
        with redirect_stdout(io.StringIO()) as output:
            sender["read_result"](stream, receipts)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(receipts, [receipt])

    def test_frame_boundaries(self):
        content = bytes(range(256))*256 + b"}~"
        wire = io.BytesIO()
        sender["frames"](io.BytesIO(content), wire, len(content))
        self.assertNotIn(b"~", wire.getvalue())
        wire.seek(0)
        for expected in (content[:65536], content[65536:]):
            part = wire.read(int(wire.read(6)))
            self.assertEqual(part.replace(b"}^", b"~").replace(b"}]", b"}"), expected)
        self.assertEqual(wire.read(), b"")
        with self.assertRaises(ValueError):
            sender["frames"](io.BytesIO(b"x"), io.BytesIO(), 2)

    def test_spent_journal_and_unexpected_progress(self):
        ssh, proc = Mock(), Mock()
        proc.check_output.return_value = sender["EXPECTED"].encode()
        proc.Popen.return_value = ssh
        with patch.dict(send.__globals__, os=Mock(), subprocess=proc, upload=Mock()), \
                patch("threading.Timer"):
            send.__globals__["os"].name = "nt"
            with self.assertRaises(ValueError):
                send("a"*40, "stage-2835-file")
            proc.Popen.assert_not_called()
            for checkpoint in (b"1", b"00", b"-1"):
                ssh.stdout = io.BytesIO(b"Ready for sealed file age1" + b"a"*58 + b" "
                                       + checkpoint + b" " + b"0"*64 + b"\n")
                with self.assertRaises(ValueError):
                    send("a"*40, "stage-2835-part1")
            send.__globals__["upload"].assert_not_called()

    def test_no_send_on_wrong_prefix_or_complete_checkpoint(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder)/"fixture"
            archive.write_bytes(b"abcdef")
            ssh = Mock(stdin=io.BytesIO())
            with patch.dict(upload.__globals__, SIZE=6, PIECE=3, ARCHIVE=str(archive),
                            PYTHON=[sys.executable], EXPECTED=hashlib.sha256(b"abcdef").hexdigest()), \
                    patch("subprocess.Popen", wraps=subprocess.Popen) as launch:
                for completed in (-1, 2):
                    with self.assertRaises(ValueError):
                        upload(ssh, "unused", completed, "0"*64)
                launch.assert_not_called()
                with self.assertRaises(ValueError):
                    upload(ssh, "unused", 1, "0"*64)
            self.assertEqual(ssh.stdin.getvalue(), b"")

    def test_resume_at_first_missing_piece(self):
        data = b"abcde"
        prefix = hashlib.sha256(data[:3]).hexdigest()
        ssh = Mock(stdin=io.BytesIO())
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder)/"fixture"
            archive.write_bytes(data)
            # Use a fixture sealer to observe the bytes selected within the Linux process.
            fixture = ('import subprocess\n'
                       'subprocess.check_output = lambda cmd, input: b"x"*200 + input\n'
                       + sender["SEAL"])
            with patch.dict(upload.__globals__, SIZE=5, PIECE=3, ARCHIVE=str(archive),
                            PYTHON=[sys.executable],
                            SEAL=fixture, EXPECTED=hashlib.sha256(data).hexdigest()), \
                    redirect_stdout(io.StringIO()):
                upload(ssh, "unused", 1, prefix)
            self.assertEqual(ssh.stdin.getvalue(), b"000202" + b"x"*200 + b"de")


if __name__ == "__main__":
    unittest.main()
