"""Exact lexical substitutions in the hash-checked diagnostic seed, not in the admission owner.

Wrap only primitive input operations. Arguments, order, comparisons, short-circuiting and the
original generic exception remain unchanged. No alternative source or second read.
"""
STATIC = {
    'os.getuid()': 'uid', 'os.geteuid()': 'effective-uid', 'platform.system()': 'system',
    'platform.machine()': 'machine', 'socket.gethostname()': 'hostname',
    'platform.freedesktop_os_release()': 'release',
    "_text('/sys/class/dmi/id/product_serial')": 'dmi', "_text('/proc/1/comm')": 'init-name',
    "os.path.samefile('/', '/proc/1/root')": 'root-compare',
    "os.listdir('/sys/class/net')": 'interfaces', "_text('/sys/class/net/lo/type')": 'loopback-type',
    "os.listdir('/sys/bus/virtio/devices')": 'virtio-list',
    "_text(f'/sys/bus/virtio/devices/{dev}/device')": 'virtio-type',
    "os.listdir('/sys/block')": 'block-list', "_text(f'/sys/block/{block}/size')": 'loop-size',
    "_text('/sys/block/vda/ro')": 'system-disk-ro', "_text('/sys/block/vdb/ro')": 'seed-disk-ro',
    "os.path.samefile('/dev/disk/by-label/cidata', '/dev/vdb')": 'seed-compare',
    "_text('/proc/self/mountinfo')": 'mountinfo', "_text('/etc/nsswitch.conf')": 'nss-read',
    "_text('/etc/resolv.conf')": 'resolver-read', 'ipaddress.ip_address(words[1])': 'resolver-parse',
}
NS = ('mnt','net','pid','user','uts')
PART = {'vda1':'root-dev','vda16':'boot-dev','vda15':'efi-dev'}
LABELS = frozenset(STATIC.values()) | {'namespace-'+n for n in NS} | set(PART.values())


def instrument(raw):
    src=raw.decode('utf-8')
    edits={call:repr(site) for call,site in STATIC.items()}
    edits["os.path.samefile(f'/proc/self/ns/{ns}', f'/proc/1/ns/{ns}')"]="'namespace-'+ns"
    edits["_text(f'/sys/class/block/{block}/dev')"]=repr(PART)+'[block]'
    for call,tag in edits.items():
        if src.count(call)!=1: raise ValueError('unreviewed admission input site')
        fn,_,args=call[:-1].partition('(')
        src=src.replace(call,'_at('+tag+', '+fn+(', '+args if args else '')+')')
    return (src+'''\n\nclass _InputFailure(ValueError): pass


def _at(site, fn, *args):
    try: return fn(*args)
    except (OSError, ValueError): raise _InputFailure(site) from None
''').encode('utf-8')
