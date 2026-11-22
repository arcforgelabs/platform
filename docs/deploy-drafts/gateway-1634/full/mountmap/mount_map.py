"""Purely host-side evidence for the intended mounts of one authenticated, unbooted image."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'stage'))
import image
from refusal import stage
from safeio import G, M, need

LINUX = '0fc63daf-8483-4772-8e79-3d69d8477de4'
XROOT = '4f68bce3-e8cd-4db1-96e7-fbcaf984b709'
XBOOTLDR = 'bc13c2ff-59e6-4262-a352-b275fd6f7172'
ESP = 'c12a7328-f81f-11d2-ba4b-00a0c93ec93b'
BIOS = '21686148-6449-6e6f-744e-656564454649'
TARGETS = {'/': 'ext4', '/boot': 'ext4', '/boot/efi': 'vfat'}
JOIN_STAGES = {'/': 'join-root', '/boot': 'join-boot', '/boot/efi': 'join-efi'}


def guid(text):
    u = UUID(text)
    need(str(u) == text.lower() and u.int != 0, 'bad GUID')
    return str(u)


def inventory(work, raw, size):
    with stage('gpt-copies'):
        image.gpt(raw, size)  # validate both headers, both table CRCs and equal entries before sfdisk
    with stage('gpt-inventory'):
        table = json.loads(image.run(['/usr/sbin/sfdisk', '--json', str(raw)], work, M))['partitiontable']
        image.geometry(table, size)  # GPT/512-byte sectors, in usable range, non-overlapping
        need(table['device'] == str(raw) and 3 <= len(table['partitions']) <= 4, 'unsupported image layout')
        disk_id = guid(table['id'])
        parts = []
        for p in table['partitions']:
            # sfdisk's node includes the original GPT slot, NOT the enumeration index.
            slot = re.fullmatch(re.escape(str(raw)) + (r'p' if str(raw)[-1].isdigit() else '') + r'([1-9][0-9]{0,2})', p['node'])
            need(slot and int(slot[1]) <= 256, 'unsupported partition number')
            parts.append(dict(slot=int(slot[1]), start=p['start'], sectors=p['size'],
                              partuuid=guid(p['uuid']), type_guid=guid(p['type'])))
        parts.sort(key=lambda p: p['slot'])
        need(len({p['slot'] for p in parts}) == len(parts) and
             len({p['partuuid'] for p in parts} | {disk_id}) == len(parts)+1, 'duplicate GPT identity')
    # Validate libfdisk's interpretation against the exact CRC-verified entries. In particular,
    # never renumber after an empty slot or silently discard a malformed occupied entry.
    with stage('gpt-crosscheck'):
        with raw.open('rb') as f:
            mbr=f.read(512); h=f.read(512)
            need(mbr[510:]==b'\x55\xaa' and mbr[450]==0xee and not any(mbr[462:510]) and
                 struct.unpack_from('<II',mbr,454)==(1,size//512-1), 'unsupported protective MBR')
            need(UUID(bytes_le=h[56:72])==UUID(disk_id) and struct.unpack_from('<QQ',h,40)==
                 (table['firstlba'],table['lastlba']), 'GPT identity disagreement')
            lba,count,width=struct.unpack_from('<QII',h,72)
            f.seek(lba*512); direct=[]
            for slot in range(1,count+1):
                entry=f.read(width)
                if entry[:16]==bytes(16):
                    need(entry==bytes(width),'inconsistent unused GPT slot')
                    continue
                start,end=struct.unpack_from('<QQ',entry,32)
                direct.append(dict(slot=slot,start=start,sectors=end-start+1,partuuid=str(UUID(bytes_le=entry[16:32])),
                                   type_guid=str(UUID(bytes_le=entry[:16]))))
            need(direct==parts,'GPT partition interpretation disagreement')
    with stage('gpt-layout'):
        kinds = [p['type_guid'] for p in parts]
        need(kinds.count(ESP) == 1 and kinds.count(BIOS) <= 1 and
             kinds.count(XBOOTLDR) <= 1 and sum(k in (LINUX,XROOT,XBOOTLDR) for k in kinds) == 2 and
             all(k in (LINUX,XROOT,XBOOTLDR,ESP,BIOS) for k in kinds) and any(k in (LINUX,XROOT) for k in kinds),
             'unsupported partition types')
    return dict(disk_guid=disk_id, sector_size=512, disk_sectors=size//512,
                first_usable=table['firstlba'], last_usable=table['lastlba'], partitions=parts)


def no_bios_filesystem(raw, p):
    # blkid(8) exit 2 folds some errors into "not identified". The low-level libblkid ABI
    # distinguishes NONE (1) from errors/ambivalence (<0); no guessed result or signature whitelist.
    lib = ctypes.CDLL('libblkid.so.1'); ptr = ctypes.c_void_p
    def api(name, result, *args):
        fn = getattr(lib, 'blkid_'+name); fn.restype=result; fn.argtypes=list(args); return fn
    new=api('new_probe',ptr); free=api('free_probe',None,ptr)
    device=api('probe_set_device',ctypes.c_int,ptr,ctypes.c_int,ctypes.c_int64,ctypes.c_int64)
    partitions=api('probe_enable_partitions',ctypes.c_int,ptr,ctypes.c_int)
    safeprobe=api('do_safeprobe',ctypes.c_int,ptr)
    probe=new(); need(probe,'cannot allocate BIOS probe')
    try:
        with raw.open('rb') as f:
            need(device(probe,f.fileno(),p['start']*512,p['sectors']*512)==0 and partitions(probe,1)==0 and
                 safeprobe(probe)==1,'unexpected or ambiguous BIOS signature')
    finally: free(probe)


def fs_info(work, raw, p):
    offset, length = p['start']*512, p['sectors']*512
    out = image.run(['/usr/sbin/blkid','-p','-O',str(offset),'-S',str(length),'-o','export',
                     '-s','TYPE','-s','UUID','-s','LABEL','-s','PTTYPE',str(raw)], work, 4096)
    fields = {}
    for line in out.decode('ascii').splitlines():
        k, sep, v = line.partition('=')
        need(sep and k not in fields and k in ('DEVNAME','TYPE','UUID','LABEL'), 'unsupported filesystem metadata')
        fields[k] = v
    kind = fields.get('TYPE')
    need(kind == ('vfat' if p['type_guid']==ESP else 'ext4'), 'GPT and filesystem type disagree')
    ident, label = fields.get('UUID',''), fields.get('LABEL','')
    need(re.fullmatch(r'[A-Za-z0-9_.-]{0,32}',label), 'unsupported filesystem label')
    # Low-level blkid can identify a filesystem by signature even if its declared extent is too long.
    with raw.open('rb') as f:
        f.seek(offset + (1024 if kind=='ext4' else 0)); h = f.read(512)
    if kind=='ext4':
        guid(ident)
        features = int.from_bytes(h[96:100], 'little')
        blocks = int.from_bytes(h[4:8], 'little')
        if features & 0x80: blocks += int.from_bytes(h[336:340], 'little') << 32
        log = int.from_bytes(h[24:28], 'little')
        need(h[56:58]==b'\x53\xef' and h[58:60]==b'\x01\x00' and not features&4 and log<=6 and
             2048 <= blocks*(1024<<log) <= length, 'unclean or uncontained ext filesystem')
    else:
        need(re.fullmatch('[0-9A-F]{4}-[0-9A-F]{4}',ident) and ident!='0000-0000', 'unsupported FAT ID')
        bps = int.from_bytes(h[11:13], 'little')
        small = int.from_bytes(h[19:21], 'little'); large = int.from_bytes(h[32:36], 'little')
        need(bps in (512,1024,2048,4096) and bool(small)!=bool(large) and (small or large)*bps <= length,
             'uncontained FAT filesystem')
    return dict(UUID=ident, LABEL=label, PARTUUID=p['partuuid'], fstype=kind)


def fstab_bytes(work, raw, root):
    with stage('fstab-stat'):
        need('?' not in str(raw), 'ambiguous debugfs offset')
        device = f"{raw}?offset={root['start']*512}"
        def read(cmd, cap):
            return image.run(['/usr/sbin/debugfs','-R',cmd,device],work,cap,
                             env={'PAGER':'/bin/cat','DEBUGFS_PAGER':'/bin/cat'})
        for path,kind in (('/etc','directory'),('/etc/fstab','regular')):
            info = read('stat '+path, 16384)
            ids = re.findall(rb'^Inode: ([1-9][0-9]*)\s+Type: '+kind.encode()+rb'\s',info,re.M)
            need(len(ids)==1,'unexpected fstab path or inode type')
        sizes = re.findall(rb'^User: .*\bSize: ([0-9]+)$',info,re.M)
        need(len(sizes)==1 and 0<int(sizes[0])<=16384,'unsupported fstab size')
    with stage('fstab-read'):
        data = read('cat <'+ids[0].decode('ascii')+'>', int(sizes[0]))
        need(len(data)==int(sizes[0]),'short fstab read')
    return data


def resolve(data, rows, root):
    with stage('fstab-record'):
        need(all(b in (9,10,13) or 32<=b<127 for b in data), 'non-text fstab')
    mapped = {}
    for line in data.decode('ascii').splitlines():
        line = line.strip()
        if not line or line.startswith('#'): continue
        with stage('fstab-record'):
            fields = line.split()
            need(4<=len(fields)<=6 and all(re.fullmatch('[0-9]+',s) for s in fields[4:]), 'unsupported fstab record')
            source,target,kind,opts = fields[:4]
            need(target in TARGETS and target not in mapped and kind==TARGETS[target], 'unexpected fstab target or type')
            # Do not interpret escaped/quoted paths, bind mounts, loop/offset, external journals or overrides.
            for opt in opts.split(','):
                need(re.fullmatch(r'defaults|discard|errors=remount-ro|umask=0?[0-7]{3}|commit=[1-9][0-9]{0,3}|shortname=winnt|relatime|noatime|ro|rw',opt),
                     'unsupported mount option')
            key,sep,value = source.partition('=')
            need(sep and key in ('LABEL','UUID','PARTUUID') and value, 'unsupported fstab source')
        with stage(JOIN_STAGES[target]):
            matches = [p for p,fs in rows if fs[key]==value]
            need(len(matches)==1 and any(p==matches[0] and fs['fstype']==kind for p,fs in rows), 'unresolved fstab source')
            mapped[target] = matches[0]
    with stage('join-map'):
        need(set(mapped)==set(TARGETS) and len({p['slot'] for p in mapped.values()})==3 and mapped['/']==root
             and root['type_guid'] in (LINUX, XROOT)
             and mapped['/boot']['type_guid'] in (LINUX, XBOOTLDR), 'incomplete or conflicting mount map')
    return [dict(target=t, fstype=TARGETS[t], **mapped[t]) for t in TARGETS]


def inspect_raw(work, raw):
    with stage('raw-input'):
        st = raw.lstat()
        need(stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode)==0o400 and st.st_nlink==1 and st.st_uid==os.geteuid()
             and 0<st.st_size<=6*G and st.st_size%512==0,'invalid private raw input')
    table = inventory(work, raw, st.st_size)
    with stage('bios-probe'):
        for p in table['partitions']:
            if p['type_guid']==BIOS: no_bios_filesystem(raw,p)
    with stage('filesystem-probe'):
        rows = [(p,fs_info(work,raw,p)) for p in table['partitions'] if p['type_guid']!=BIOS]
    with stage('filesystem-identity'):
        for key in ('UUID','LABEL'):
            values = [fs[key] for _,fs in rows if fs[key]]
            need(len(set(values))==len(values), 'ambiguous filesystem identifiers')
    with stage('root-select'):
        roots = [p for p,fs in rows if fs['LABEL']=='cloudimg-rootfs' and
                 fs['fstype']=='ext4' and p['type_guid'] in (LINUX, XROOT)]
        need(len(roots)==1,'no unique Canonical root filesystem')
    mounts = resolve(fstab_bytes(work,raw,roots[0]),rows,roots[0])
    canonical = json.dumps(table,sort_keys=True,separators=(',',':')).encode('ascii')
    return dict(**table, gpt_sha256=hashlib.sha256(canonical).hexdigest(), mounts=mounts)
