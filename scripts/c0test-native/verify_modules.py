"""Verify only transitively USED module source trees against upstream go.sum.
Algorithm: golang.org/x/mod/sumdb/dirhash.Hash1 + HashDir, no network/dependency.
Stock go mod verify requires absent UNUSED modules' metadata in this offline
partial cache; it cannot select a package closure. We do not fetch those modules
or weaken checking: hash every file in each module used by helper AND its tests.
"""
import base64, hashlib, json, pathlib

def hash_dir(root, prefix):
    root=pathlib.Path(root);files=[]
    for f in root.rglob('*'):
        if f.is_symlink():raise ValueError('module symlink refused')
        if f.is_file():files.append((prefix+'/'+f.relative_to(root).as_posix(),f))
    h=hashlib.sha256()
    for name,f in sorted(files):
        if '\n' in name or f.stat().st_size>128<<20:raise ValueError('module file refused')
        inner=hashlib.sha256()
        with f.open('rb') as stream:
            for block in iter(lambda:stream.read(1<<20),b''):inner.update(block)
        h.update((inner.hexdigest()+'  '+name+'\n').encode())
    return 'h1:'+base64.b64encode(h.digest()).decode()

def verify(raw, go_sum, cache):
    sums={tuple(line.split()[:2]):line.split()[2] for line in go_sum.splitlines() if len(line.split())==3}
    modules={};decoder=json.JSONDecoder();text=raw.decode();offset=0
    while offset<len(text):
        while offset<len(text) and text[offset].isspace():offset+=1
        if offset==len(text):break
        p,offset=decoder.raw_decode(text,offset);m=p.get('Module')
        if not m or m.get('Main'):continue
        if m.get('Replace'):
            replacement=m['Replace']
            if (m['Path'],m['Version'],replacement.get('Path'),replacement.get('Version'))!=('github.com/hashicorp/hcl/v2','v2.20.1','github.com/opentofu/hcl/v2','v2.20.2-0.20260427110253-11bc5ebf0f63') or replacement.get('Replace'):raise ValueError('unsupported replacement')
            m=replacement
        if not m.get('Dir') or not m.get('Version'):raise ValueError('unpinned dependency')
        key=(m['Path'],m['Version']);wanted=sums.get(key)
        if not wanted or m.get('Sum')!=wanted:raise ValueError('module sum not pinned')
        root=pathlib.Path(m['Dir']).resolve();root.relative_to(cache.resolve())
        if key not in modules:
            if hash_dir(root,'@'.join(key))!=wanted:raise ValueError('module content mismatch')
            modules[key]={'path':key[0],'version':key[1],'sum':wanted}
    if not modules:raise ValueError('empty dependency closure')
    return [modules[k] for k in sorted(modules)]
