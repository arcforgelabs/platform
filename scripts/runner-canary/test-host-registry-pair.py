"""Synthetic public data. Two isolated Linux identities and no network listener."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import os
import pwd
import signal
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import host_registration
import host_registry as registry
import host_registry_pair as pair
import host_google


class Test(unittest.TestCase):
    def test_wrong_process(self):
        fd = os.pidfd_open(os.getpid())
        try:
            with self.assertRaises(RuntimeError):
                pair.Peer(os.getpid()+1, fd).check()
        finally:
            os.close(fd)

    @unittest.skipUnless(os.geteuid() == 0, "needs separate temporary Linux identities")
    def test_roundtrip(self):
        key = Ed25519PrivateKey.generate()
        fields = {name:sha256(name.encode()).hexdigest() for name in registry.Pins.__annotations__}
        fields["source"] = fields["source"][:40]
        fields.update({name:bytes.fromhex(fields[name]) for name in registry._KEYS})
        fields["signer"] = key.public_key().public_bytes(serialization.Encoding.Raw,
                                                       serialization.PublicFormat.Raw)
        pins = registry.Pins(**fields)
        row = dict(registry._fixed(pins), jobs={k:"job-"+k for k in registry.LANES},
                   pins={k:"sha256:"+sha256(k.encode()).hexdigest() for k in registry.LANES})
        raw = registry._canonical(row)
        signature = key.sign(registry.DOMAIN+raw)

        def serve():
            with registry.reserve() as attempt:
                digest = attempt.install_once(raw, signature)
            self.assertEqual(registry.load(), row)
            return digest

        def read(*args):
            self.assertEqual(registry.load(), row)
            self.assertEqual(registry.load(), row)
            return row["pins"], row["jobs"]

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o711)
            link, a, b = (root/name for name in ("link","authority","dispatcher"))
            for directory, uid, gid, mode in ((link,51101,51102,0o2710),
                                             (a,51101,51101,0o700),(b,51102,51102,0o700)):
                directory.mkdir()
                os.chown(directory,uid,gid)
                directory.chmod(mode)
            users = {name: SimpleNamespace(pw_uid=u,pw_gid=u)
                     for name,u in (("writer-supervisor",51101),("writer-dispatch",51102))}
            ep = host_registration.Endpoint("100.64.0.1",pins.device_sha256,
                                             pins.client_certificate_sha256,b,"a"*64)
            with patch.object(pwd, "getpwnam",side_effect=users.__getitem__), \
                    patch.multiple(pair,_DIRECTORY=link,_SOCKET=link/"reg.sock",_SUPERVISOR=a,_DISPATCH=b), \
                    patch.object(pair, "_trusted_parents"), patch.object(host_registration,"serve",serve), \
                    patch.object(host_google,"bind_once",read):
                for mode in ("register","read","replay"):
                    worker = os.fork()
                    if not worker:
                        try:
                            signal.alarm(8)
                            r,w = os.pipe()
                            pid = os.fork()
                            if not pid:
                                signal.alarm(6)
                                os.close(w)
                                parent = os.getppid()
                                peer = pair.Peer(parent,os.pidfd_open(parent))
                                os.setgroups([])
                                os.setgid(51102)
                                os.setuid(51102)
                                self.assertEqual(os.read(r,1),b"1")
                                if mode == "register":
                                    self.assertEqual(pair.register(peer,pins,ep),sha256(raw).hexdigest())
                                elif mode == "read":
                                    self.assertEqual(pair.bind(peer,pins,{},0,{}),(row["pins"],row["jobs"]))
                                else:
                                    with self.assertRaises((RuntimeError,OSError)):
                                        pair.register(peer,pins,ep)
                                self.assertIsNone(registry.INSTALLATION)
                                self.assertIsNone(host_registration.INSTALLATION)
                                os._exit(0)
                            os.close(r)
                            peer = pair.Peer(pid,os.pidfd_open(pid))
                            os.setgroups([])
                            os.setgid(51101)
                            os.setuid(51101)
                            def run():
                                return pair.supervise(peer,pins,enroll=mode!="read",
                                                      ready=lambda: os.write(w,b"1")==1)
                            if mode == "replay":
                                with self.assertRaises((RuntimeError,OSError)):
                                    run()
                            else:
                                self.assertEqual(run(),sha256(raw).hexdigest())
                            self.assertEqual(os.waitpid(pid,0),(pid,0))
                            os._exit(0)
                        except BaseException:
                            import traceback
                            traceback.print_exc()
                            os._exit(1)
                    self.assertEqual(os.waitpid(worker,0),(worker,0))
                    self.assertFalse(pair._SOCKET.exists())


if __name__ == "__main__":
    unittest.main()
