"""Private checkout checks without service access."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import Mock, patch

import stage_workspace as w


class Check(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(w, "_ROOT", root))
        self.enterContext(patch.object(w.native, "locked", return_value=1))
        self.enterContext(patch.object(w.unit, "_trusted"))
        self.enterContext(patch.object(w.unit, "_absent"))
        self.enterContext(patch.object(os, "statvfs", return_value=Mock(f_flag=0)))
        self.job = root / "writer-restore.abc123"
        self.source = "1"*40
        self.api = Mock()
        self.api.snapshot.return_value = "snapshot"
        self.api.selected.return_value = self.source
        self.api.checkout.return_value = self.api.verify_job_copy.return_value = str(self.job / "tree")
        self.api.manifest.side_effect = [{}, {".platform-approved-source": ["file"]}]
        self.admission = Mock()
        self.admission.strict_main_once.return_value = True
        self.owner = w.SourceOwner(self.api, self.admission, self.source, "snapshot")

    def run_once(self):
        return self.owner.strict_main(self.job, self.source, 1)

    def test_replay(self):
        self.assertIs(self.run_once(), True)
        with self.assertRaises(RuntimeError):
            self.run_once()
        self.api.checkout.assert_called_once()

    def test_drift(self):
        self.api.manifest.side_effect = [{}, {".platform-approved-source": ["file"], "other": ["file"]}]
        with self.assertRaises(RuntimeError):
            self.run_once()

    def test_reject(self):
        self.admission.strict_main_once.return_value = 1
        with self.assertRaises(RuntimeError):
            self.run_once()
        self.api.checkout.assert_not_called()


if __name__ == "__main__":
    main()
