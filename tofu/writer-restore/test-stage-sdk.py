"""Synthetic staging check. Run in a fresh interpreter with no network."""
import time
import hashlib, runpy, sys
from pathlib import Path
from unittest.mock import Mock,patch

if not __debug__:
    raise RuntimeError("Requires assertions")
def audit(ev,args):
    if ev.startswith("socket."): raise RuntimeError("No network allowed")
sys.addaudithook(audit)
sys.path.insert(0,str(Path(__file__).resolve().parent))
import stage_bundle as m, botocore
print('SDK',botocore.__version__)
body=runpy.run_path(str(m.HERE/'prepare-bundle.py'))['payload']()
digest=hashlib.sha256(body).hexdigest()
print(len(body),digest)
signed=[]
def sign(self,*a,**kw):
    req=real_sign(self,*a,**kw)
    if kw.get('ticket'):
        signed.append(req.url)
    return req
real_sign=m._Object._sign
etag='"'+'e'*32+'"'
events=[]
nonce=None
def request(method,path,headers,payload):
    global nonce
    events.append(method)
    if '?' in path:
        assert 'https://'+m.HOST+path==signed[0]
        return (404,)
    headers={k.lower():v for k,v in headers.items()}
    assert headers["x-amz-security-token"]=="w"*32
    assert headers["x-amz-content-sha256"]==hashlib.sha256(payload or b'').hexdigest()
    names=headers["authorization"].split("SignedHeaders=")[1].split(',')[0].split(';')
    if method=='PUT':
        assert nonce is None and payload==body
        nonce=headers[m.OWNER]
        assert headers['if-none-match']=='*' and 'if-none-match' in names and m.OWNER in names
        return (200,None,etag,b'')
    if method=='GET':
        return (404,) if 'DELETE' in events else (200,nonce,etag,body)
    assert method=='DELETE' and 'if-match' in names
    if events.count('DELETE')==1 and 'PROBE' not in events:
        assert headers['if-match']=='"0'+etag[2:] and not signed
        events[-1]='PROBE'
        return (412,)
    assert headers['if-match']==etag
    return (204,)
owner=Mock()
owner.probe.return_value=owner.qualified.return_value=owner.deleting.return_value=True
owner.current.return_value=owner.reserve.return_value=owner.cleared.return_value=True
with patch.object(m,'_request',request), patch.object(m._Object,'_sign',sign), patch("http.client.HTTPSConnection") as https:
    conn=https.return_value
    conn.getresponse.return_value.status=200
    conn.getresponse.return_value.read.return_value=body
    def consume(ticket):
        assert ticket.pop('digest')==digest
        assert 'https://'+m.HOST+conn.request.call_args.args[1]==signed[0]
        assert 'X-Amz-Expires=900&' in signed[0]
        return True
    path=m.PREFIX+digest+".json"
    writer=m.Session(path,m.WRITE,int(time.time())+1140,'a'*32,'b'*64,'w'*32)
    reader=m.Session(path,m.READ,int(time.time())+1100,'c'*32,'d'*64,'r'*32+'+/=')
    assert m.stage(digest,writer,reader,owner,consume)
    assert '%2B%2F%3D' in signed[0] and 'w'*32 not in signed[0]
    owner.cleared.assert_called_once()
    assert events==['PUT','GET','PROBE','GET','GET','DELETE','GET','GET']
    print('PASS signed conditional PUT, signed mismatched DELETE, unchanged GET, installer exact path, signed conditional DELETE, simulated readback and URL denial. Network disabled.')
