import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/"release"))
import confinement
import inputs


class Inputs(unittest.TestCase):
    def test_disk_or_swap_refused_before_first_call(self):
        send=Mock()
        base=Path("/run/console-2059/inputs")
        swap="Filename Type Size Used Priority"
        for info in (swap,swap+"\n/dev/test"):
            with patch("confinement.resource.getrlimit",return_value=(0,0)), \
                 patch.object(Path,"read_text",side_effect=[info,"1 2 0:3 / "+str(base)+" rw,nodev,nosuid,noexec - ext4 none rw"]):
                with self.assertRaises(ValueError):
                    inputs.receive(base,"a"*64,"b"*64,send)
        send.assert_not_called()

    def test_sample_only(self):
        # No real data or credentials. Model a private root mount in a temporary folder.
        base=Path(self.enterContext(tempfile.TemporaryDirectory()))
        source=base/"src"
        target=base/"dst"
        target.mkdir(mode=0o700)
        files={}
        for name in ["tofu/console/main.tf","customers/c00000.yaml"]+[f"catalogue/{i}" for i in range(282)]:
            path=source/name
            path.parent.mkdir(exist_ok=True,parents=True)
            value=name.encode()
            path.write_bytes(value)
            files[name]=inputs.digest(value)
        public={k:v for k,v in files.items() if not k.startswith("customers/")}
        self.enterContext(patch.object(inputs,"PUBLIC_HASH",inputs.digest(inputs.canonical(public))))
        self.enterContext(patch.object(inputs,"memory_only"))
        self.enterContext(patch.object(inputs,"before_transfer"))
        self.enterContext(patch.object(inputs.os,"chown"))
        binding="1"*64
        stream=inputs.Source(source/"tofu/console",files,binding,lambda:True)
        if target.stat().st_uid!=0:
            with self.assertRaises(ValueError):
                inputs.receive(target,binding,stream.pin,stream.next)
            self.assertEqual(stream.index,0)
            stream.next(inputs.request(binding,0))
            stream.next(inputs.request(binding,1))
        else:
            self.assertEqual(inputs.receive(target,binding,stream.pin,stream.next),files)
        with self.assertRaises(ValueError):
            stream.next(inputs.request(binding,0))
