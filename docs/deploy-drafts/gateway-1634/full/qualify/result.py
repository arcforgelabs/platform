"""One bounded record. The nonce binds a boot attempt, not a cryptographic guest identity."""
import re

PREFIX = b'STOCK_1634_QUAL '
FIELDS = ('admission','gio','libbpf','manager','exec_guard')
CHOICES = (('ok','refused'),('loaded','unavailable','untested'),('loaded','unavailable','untested'),
           ('restart-seen','ambiguous','untested'),('controls-seen','ambiguous','untested'))


def verdict(status):
    values=status.split('.')
    if len(values)!=len(FIELDS) or any(v not in choices for v,choices in zip(values,CHOICES)):
        raise ValueError('invalid qualification enums')
    admission,gio,bpf,mgr,guard=values
    if admission!='ok':
        if (gio=='untested')!=(bpf=='untested') or [mgr,guard]!=['untested']*2: raise ValueError('unadmitted activity')
    elif ('untested' in (gio,bpf) or (gio=='loaded')!=(mgr!='untested') or (bpf=='loaded')!=(guard!='untested')):
        raise ValueError('inconsistent qualification controls')
    return dict(zip(FIELDS,values)) | dict(qualified=all(v==opts[0] for v,opts in zip(values,CHOICES)))


def parse(raw,nonce):
    if type(raw) is not bytes or not 0<len(raw)<=1024**2 or not re.fullmatch('[0-9a-f]{32}',nonce):
        raise ValueError('invalid serial envelope')
    # Require exactly one reserved marker, at a line boundary, and a terminating newline.
    if raw.count(PREFIX)!=1: raise ValueError('missing or repeated qualification')
    m=re.search(rb'(?:^|\n)'+PREFIX+nonce.encode()+rb' ([a-z.\-]{1,96})\r?\n',raw)
    if not m: raise ValueError('unbound or malformed qualification')
    return verdict(m[1].decode('ascii'))
