"""Regression checks for retiring the frozen Customer Keycloak database."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location("local_postgres", Path(__file__).with_name("local-postgres.py"))
db = importlib.util.module_from_spec(spec)
spec.loader.exec_module(db)
DB_ID = "b" * 64


class Retirement(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.state = Path(scratch.name)
        self.intent, self.done = self.state / "intent", self.state / "done"
        self.container, self.volume = True, True
        self.status, self.volume_owner = "exited", "keycloak"
        self.other_attachment, self.reject_volume_remove = False, False
        self.deleted = []

        def du(argv, *, text):
            self.assertEqual(argv, ["du", "--summarize", "--block-size=1", "--", "/old/database"])
            self.assertTrue(text)
            return "4096\t/old/database"

        for target, options in (
            ("STATE", {"new": self.state}),
            ("docker", {"side_effect": self.docker}),
            ("private_file", {"side_effect": lambda path: path.read_text()}),
        ):
            replacement = patch.object(db, target, **options)
            replacement.start()
            self.addCleanup(replacement.stop)
        replacement = patch.object(db.subprocess, "check_output", side_effect=du)
        replacement.start()
        self.addCleanup(replacement.stop)

    def docker(self, *args):
        if args[:2] == ("container", "ls"):
            identifiers = [DB_ID] if self.container else []
            if self.other_attachment:
                identifiers.append("c" * 64)
            return "\n".join(identifiers)
        if args[:2] == ("volume", "ls"):
            return db.VOLUME if self.volume else ""
        if args[:2] == ("container", "inspect"):
            if args[3] == "{{.Id}} {{json .Mounts}}":
                mount = json.dumps([{"Type": "volume", "Name": db.VOLUME}])
                return "\n".join(f"{identifier} {mount}" for identifier in args[4:])
            self.assertEqual(args[-1], DB_ID)
            return "\n".join(map(json.dumps, [
                self.status, "no", {"com.docker.compose.project": "keycloak", "com.docker.compose.service": "db"},
                [{"Type": "volume", "Name": db.VOLUME, "Destination": db.DESTINATION}],
            ]))
        if args[:2] == ("volume", "inspect"):
            self.assertEqual(args[-1], db.VOLUME)
            return json.dumps({
                "Name": db.VOLUME, "Driver": "local", "Scope": "local", "Options": None,
                "Mountpoint": "/old/database",
                "Labels": {"com.docker.compose.project": self.volume_owner, "com.docker.compose.volume": "db"},
            })
        if args == ("container", "rm", DB_ID):
            self.container = False
            self.deleted.append(DB_ID)
            return DB_ID
        if args == ("volume", "rm", db.VOLUME):
            if self.reject_volume_remove:
                raise subprocess.CalledProcessError(1, args)
            self.volume = False
            self.deleted.append(db.VOLUME)
            return db.VOLUME
        self.fail(f"unexpected Docker command {args}")

    def retire(self):
        return db.retire(DB_ID, self.intent, self.done, self.container, self.volume)

    def test_running_database_refuses_retirement(self):
        self.status = "running"
        with self.assertRaisesRegex(ValueError, "not stopped"):
            self.retire()
        self.assertFalse(self.deleted)
        self.assertFalse(self.intent.exists())

    def test_unknown_volume_owner_refuses_retirement(self):
        self.volume_owner = "other"
        with self.assertRaisesRegex(ValueError, "unexpected Docker volume ownership"):
            self.retire()
        self.assertFalse(self.deleted)

    def test_shared_volume_refuses_retirement(self):
        self.other_attachment = True
        with self.assertRaisesRegex(ValueError, "unexpected attachment"):
            self.retire()
        self.assertFalse(self.deleted)
        self.assertFalse(self.intent.exists())

    def test_retries_after_container_removal(self):
        self.reject_volume_remove = True
        with self.assertRaises(subprocess.CalledProcessError):
            self.retire()
        self.assertEqual(self.deleted, [DB_ID])
        self.assertTrue(self.intent.is_file())
        self.reject_volume_remove = False
        self.assertEqual(self.retire()["bytes"], 4096)
        self.assertEqual(self.deleted, [DB_ID, db.VOLUME])
        self.assertFalse(self.intent.exists())
        self.assertEqual(db.read_record(self.done, DB_ID)["bytes"], 4096)


if __name__ == "__main__":
    unittest.main()
