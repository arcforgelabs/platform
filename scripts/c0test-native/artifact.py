"""Private binary-byte identity primitive for the selected immutable tool shelf.
Unused until the installed-owner/custody owner selects the reviewed manifest pin.
No caller input, installation, key access, subprocess, admission or digest output.
"""
import hashlib, json, os, re, stat

class Refused(Exception): pass

def _refuse(): raise Refused('native artifact refused')
def _check(s, mode=None):
    if s.st_uid!=0 or s.st_gid!=0 or s.st_mode & 0o7022 or (mode is not None and stat.S_IMODE(s.st_mode)!=mode): _refuse()
def _identity(s): return (s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_gid,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
def _open(name, parent, directory=False):
    flags=os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW|(os.O_DIRECTORY if directory else 0)
    fd=os.open(name,flags,dir_fd=parent)
    try:
        s=os.fstat(fd);_check(s)
        if directory and not stat.S_ISDIR(s.st_mode): _refuse()
        if not directory and (not stat.S_ISREG(s.st_mode) or s.st_nlink!=1): _refuse()
        return fd
    except BaseException: os.close(fd); raise

def _bytes(fd, limit):
    s=os.fstat(fd)
    if s.st_size<1 or s.st_size>limit: _refuse()
    b=os.pread(fd,s.st_size+1,0)
    if len(b)!=s.st_size or _identity(s)!=_identity(os.fstat(fd)): _refuse()
    return b

class _Artifact:
    def __init__(self, directories, files, manifest):
        self._dirs=directories;self._files=files;self._manifest=manifest
    def recheck(self):
        # Recheck descriptor bytes AND the selected shelf namespace at use.
        for parent,name,fd,identity in self._dirs:
            if _identity(os.fstat(fd))!=identity: _refuse()
            _check(os.fstat(fd))
            if parent is not None and _identity(os.stat(name,dir_fd=parent,follow_symlinks=False))!=identity: _refuse()
        for name,fd,identity,h,mode,limit in self._files:
            _check(os.fstat(fd),mode)
            if _identity(os.fstat(fd))!=identity or _identity(os.stat(name,dir_fd=self._dirs[-1][2],follow_symlinks=False))!=identity or hashlib.sha256(_bytes(fd,limit)).hexdigest()!=h: _refuse()
    def helper_fd(self):
        self.recheck()
        return next(fd for name,fd,*_ in self._files if name=='platform-c0test-inspect')
    def close(self):
        for _,fd,*_ in self._files: os.close(fd)
        for _,_,fd,_ in reversed(self._dirs): os.close(fd)
        self._files=[];self._dirs=[]

def acquire(shelf, expected_manifest_sha256):
    """Owner-only inputs, derived from reviewed selected source, NEVER route args.
    Returns retained identity, not bool. Call helper_fd immediately before exec.
    U0 must keep this handle and add helper/schema/manifest to its fixed OWNERS;
    U2 must bind the process result to the acquired ciphertext and bundle.
    """
    if not re.fullmatch(r'/opt/platform-tools/releases/[a-f0-9]{40}',shelf) or not re.fullmatch(r'[a-f0-9]{64}',expected_manifest_sha256): _refuse()
    dirs=[];files=[]
    try:
        root=os.open('/',os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC);_check(os.fstat(root));dirs.append((None,'/',root,_identity(os.fstat(root))))
        for name in (shelf+'/libexec/c0test-native').strip('/').split('/'):
            parent=dirs[-1][2];fd=_open(name,parent,True);dirs.append((parent,name,fd,_identity(os.fstat(fd))))
        parent=dirs[-1][2];fd=_open('manifest.json',parent)
        files.append(('manifest.json',fd,_identity(os.fstat(fd)),expected_manifest_sha256,0o644,65536))
        raw=_bytes(fd,65536)
        if hashlib.sha256(raw).hexdigest()!=expected_manifest_sha256: _refuse()
        manifest=json.loads(raw)
        if manifest['schema_version']!=1 or manifest['component']!='platform-c0test-inspect' or manifest['api_version']!=1 or manifest['scope']!='EFFECTIVE_PATHS_ONLY' or manifest['platform']!='linux/amd64': _refuse()
        if set(manifest['files'])!={'platform-c0test-inspect','c0test-host-native.json','modules.txt'}: _refuse()
        for name in sorted(manifest['files']):
            spec=manifest['files'][name];fd=_open(name,parent);limit=128<<20 if name=='platform-c0test-inspect' else 1<<20
            mode=0o755 if name=='platform-c0test-inspect' else 0o644
            files.append((name,fd,_identity(os.fstat(fd)),spec['sha256'],mode,limit))
            b=_bytes(fd,limit)
            if spec['size']!=len(b) or spec['mode']!=format(mode,'04o') or hashlib.sha256(b).hexdigest()!=spec['sha256']: _refuse()
            if name=='platform-c0test-inspect' and (b[:7]!=b'\x7fELF\x02\x01\x01' or b[18:20]!=b'\x3e\x00'): _refuse()
        result=_Artifact(dirs,files,manifest);result.recheck();return result
    except BaseException:
        for _,fd,*_ in files: os.close(fd)
        for _,_,fd,_ in reversed(dirs): os.close(fd)
        raise Refused('native artifact refused') from None
