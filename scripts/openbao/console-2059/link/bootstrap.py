"""Public certificate handoff. Private material never leaves the endpoint."""
import hashlib
import os
import re
import ssl
import time
from channel import Channel, HOST, check, context

def identity(snapshot):
    check(snapshot.run==53078342034 and snapshot.source=="cb9a7e723877c238e6d3acc125f623a875baffc5"
        and snapshot.confirmation=="366fdc890dd13b07335d4af441449896d7999df1647fbb5df06ccd204be22e7e"
        and re.fullmatch("[0-9a-f]{32}",snapshot.instance)
        and re.fullmatch("sha256:[0-9a-f]{64}",snapshot.digest)
        and type(snapshot.end_ms) is int and time.time()*1000<snapshot.end_ms<=time.time()*1000+1200000)
    return "|".join(("console-2059-v1",str(snapshot.run),snapshot.source,snapshot.confirmation,
                     snapshot.instance,snapshot.digest,str(snapshot.end_ms))).encode("ascii")


def fingerprint(pem):
    check(type(pem) is str and 0<len(pem)<=3072)
    cert=ssl.PEM_cert_to_DER_cert(pem)
    check(pem==ssl.DER_cert_to_PEM_cert(cert))
    return hashlib.sha256(cert).hexdigest()


class Exchange:
    def __init__(self, snapshot, public_pem, server):
        self.scope=identity(snapshot)
        self.digest=fingerprint(public_pem)
        self.server=server
        self.used=False
        self.pid=os.getpid()
        self.deadline=snapshot.end_ms//1000

    def connect(self, trusted, snapshot, cert_path, key_path):
        # The owner reads the exact instance's public certificate via the private
        # control plane. Never enroll a certificate received on the data link.
        check(not self.used and os.getpid()==self.pid and identity(snapshot)==self.scope)
        self.used=True
        check(trusted.current(snapshot) is True and trusted.private_binding(snapshot) is True)
        runner,owner=trusted.pinned_pair(snapshot)
        check(fingerprint(runner)!=fingerprint(owner))
        here,peer=(owner,runner) if self.server else (runner,owner)
        check(self.digest==fingerprint(here))
        ctx=context(self.server,cert_path,key_path,peer)
        check(trusted.current(snapshot) is True)
        self.binding=hashlib.sha256(self.scope+b"|"+fingerprint(runner).encode()+b"|"+fingerprint(owner).encode()).hexdigest()
        return Channel(ctx,fingerprint(peer),self.deadline,self.server)
