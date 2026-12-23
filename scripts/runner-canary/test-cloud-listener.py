"""No network. Check exact binding, one-use journal and loss during accept."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import cloud_listener as mod


class Listener(unittest.TestCase):
    def test_attempt(self):
        with TemporaryDirectory() as root:
            address = "100.91.0.4"
            exchange = object.__new__(mod.Exchange)
            exchange._address = address
            exchange._directory = Path(root)
            exchange._common = {"key": {"scope": "1" * 64}}
            exchange.handle = MagicMock()
            owner = SimpleNamespace(exchange=exchange, current=MagicMock(return_value=True))
            listener = MagicMock()
            listener.__enter__.return_value = listener
            listener.getsockname.return_value = (address, 9443)
            listener.get_inheritable.return_value = False
            listener.getsockopt.side_effect = lambda level, opt, *args: (
                b"tailscale0" + bytes(1) if opt == mod.socket.SO_BINDTODEVICE else 0)
            frame = MagicMock()
            frame.__enter__.return_value = frame
            listener.accept.return_value = frame, None
            info = bytes(20) + mod.socket.inet_aton(address)
            with (patch.object(mod, "INSTALLATION", owner),
                  patch.object(mod, "account", return_value=os.geteuid()),
                  patch.object(mod.socket, "socket", return_value=listener),
                  patch.object(mod.fcntl, "ioctl", return_value=info) as interface,
                  patch.object(mod.select, "select", return_value=([listener], [], []))):
                with self.assertRaises(RuntimeError):
                    with mod.serve() as receive:
                        receive()
                        listener.bind.assert_called_once_with((address, 9443))
                        exchange.handle.assert_called_once_with(frame)
                        interface.return_value = bytes(24)
                        with self.assertRaises(RuntimeError):
                            receive()
                        listener.close.assert_called_once()
                        interface.return_value = info
                        with self.assertRaises(RuntimeError):
                            receive()
                with self.assertRaises(FileExistsError):
                    with mod.serve():
                        self.fail("reopened an interrupted listener")
                self.assertEqual(exchange.handle.call_count, 1)


if __name__ == "__main__":
    unittest.main()
