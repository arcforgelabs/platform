from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch, Mock
from uuid import uuid4
import unittest

import pilot_engine as engine


class Pilot(unittest.TestCase):
    def test_lost_dispatch_remains_claimed(self):
        with TemporaryDirectory() as directory:
            source = "b"*40
            installed = {"qualification": "e"*64}
            plan = "c"*64
            service = Mock()
            service.journal = Path(directory)
            service.approved.return_value = service.consume.return_value = True
            service.exclusive.side_effect = lambda *args: nullcontext(SimpleNamespace(
                identity="f"*64, generation=1, pause_id=str(uuid4()), check=lambda: True))
            service.api.get.return_value = {"sha": source}
            service.api.post.side_effect = TimeoutError
            def dispatch(api, source, **inputs):
                body = engine.WriterInputs(engine.PILOT, plan, "create", "github").dispatch_body()
                api.post(engine.DISPATCH_PATH, body)
            with (patch.object(engine, "dispatch_create", dispatch),
                  patch.object(engine.writer_release, "DELEGATION_SHA256", engine.digest(installed)),
                  patch.object(engine.writer_release, "ISSUER_QUALIFICATION", installed["qualification"]),
                  patch.object(engine.writer_release, "check")):
                args = (service, installed, source, "create", plan, dict(manifest={}, receipt={}, settings={}), "permit")
                with self.assertRaises(TimeoutError):
                    engine.dispatch(*args)
                with self.assertRaises(FileExistsError):
                    engine.dispatch(*args)
                service.api.post.assert_called_once()
                service.exclusive.assert_called_once()
                service.consume.assert_called_once()
                service.finish.assert_not_called()


if __name__ == "__main__":
    unittest.main()
