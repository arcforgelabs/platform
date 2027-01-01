import os,shutil,subprocess,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
from bootstrap import Exchange,HOST
from types import SimpleNamespace
from time import time

def snapshot():
    return SimpleNamespace(run=53078342034,source="cb9a7e723877c238e6d3acc125f623a875baffc5",
        confirmation="366fdc890dd13b07335d4af441449896d7999df1647fbb5df06ccd204be22e7e",
        instance="1"*32,digest="sha256:"+"2"*64,end_ms=int(time()*1000)+180000)

class Pins(unittest.TestCase):
    def test_pair(self):
        folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        exe=shutil.which("openssl") or "C:/Program Files/Git/usr/bin/openssl.exe"
        def one(host):
            c,k=folder/(host+".pem"),folder/(host+".key")
            subprocess.run([exe,"req","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:prime256v1",
                "-noenc","-keyout",str(k),"-out",str(c),"-days","1","-subj","/CN="+host,
                "-addext","subjectAltName=DNS:"+host],check=True,stderr=subprocess.DEVNULL)
            return c,k,c.read_text()
        c,k,runner=one("runner.invalid")
        a,b,owner=one(HOST)
        pin=Mock()
        pin.current.return_value=pin.private_binding.return_value=True
        pin.pinned_pair.return_value=runner,owner
        s=snapshot()
        x,y=Exchange(s,runner,False),Exchange(s,owner,True)
        client=x.connect(pin,s,c,k)
        server=y.connect(pin,s,a,b)
        self.assertEqual(x.binding,y.binding)
        self.assertEqual(client.call(b"session",lambda data:server.serve(data,lambda body:body)),b"session")
        with self.assertRaises(ValueError): x.connect(pin,s,c,k)
        z=Exchange(s,runner,False)
        s.instance="9"*32
        with self.assertRaises(ValueError): z.connect(pin,s,c,k)
