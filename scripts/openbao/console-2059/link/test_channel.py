from pathlib import Path
import hashlib,ssl,subprocess,tempfile,time,unittest
from channel import Channel, context, HOST, LIMIT

class Link(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        binary = "openssl"
        def cert(name):
            key,pem = folder/(name+".key"),folder/(name+".crt")
            subprocess.run([binary,"req","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:prime256v1",
                            "-noenc","-keyout",str(key),"-out",str(pem),"-days","1","-subj","/CN="+name,
                            "-addext","subjectAltName=DNS:"+name],check=True,stderr=subprocess.DEVNULL)
            return pem,key,hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem.read_text())).hexdigest()
        c,k,p = cert("runner.invalid")
        s,t,q = cert(HOST)
        until = int(time.time())+180
        self.client = Channel(context(False,c,k,s.read_text()),q,until,False)
        self.server = Channel(context(True,s,t,c.read_text()),p,until,True)
        self.seen = []
    def post(self,b):
        self.seen.append(b)
        return self.server.serve(b,lambda d:d[::-1])
    def test_roundtrip(self):
        for b in (b"private-test-only"*8000,b"x"*LIMIT):
            self.assertEqual(self.client.call(b,self.post),b[::-1])
            self.assertTrue(all(b[:64] not in packet for packet in self.seen))
    def test_last_call(self):
        for _ in range(64):
            self.assertEqual(self.client.call(b"ok",self.post),b"ko")
        self.assertEqual((self.server.count,self.client.count,len(self.seen)),(64,64,65))
        with self.assertRaises(ValueError):
            self.client.call(b"extra",self.post)
        self.assertEqual(len(self.seen),65)
    def test_wrong_pin(self):
        self.server.peer="f"*64
        with self.assertRaises(ValueError): self.client.call(b"read",self.post)
    def test_lost(self):
        def lost(b):
            reply=self.post(b)
            return reply if not self.server.ready else b""
        with self.assertRaises(ValueError): self.client.call(b"read",lost)
        with self.assertRaises(ValueError): self.client.call(b"read",self.post)
    def test_expired(self):
        self.server.until = 0
        with self.assertRaises(ValueError): self.client.call(b"read",self.post)

if __name__=="__main__": unittest.main()
