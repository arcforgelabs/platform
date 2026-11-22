"""Host-side whitelist for the ONLY additional private-log metadata. Never a permit."""
import re

NAME = r'[a-z0-9][a-z0-9.+-]{0,95}'
STEM = NAME + r'(?::[a-z0-9-]{1,16})?'
VER = r'[0-9][a-zA-Z0-9.+:~-]{0,95}'
HEX = r'[a-f0-9]{64}'
ACTIONS = {'interest','interest-await','interest-noawait','activate','activate-await','activate-noawait'}
MEMBERS = {'preinst','postinst','prerm','postrm','config','triggers'}
FLAGS = {'service-manager','service-helper','process-launch','trigger-helper','python-helper','connector','workload',
         'review-required','literal-noop','declarations'}


def need(test):
    if not test:
        raise ValueError('invalid static inventory receipt')


def token(s, fmt):
    return type(s) is str and re.fullmatch(fmt,s) is not None


def seq(x,n):
    return type(x) is list and len(x) <= n


def path(s):
    return token(s, r'/(?:[A-Za-z0-9_.+@:-]+/)*[A-Za-z0-9_.+@:-]+') and len(s)<=256 and not {'.','..'}.intersection(s.split('/'))


def validate(x):
    need(type(x) is dict and set(x)=={'activation','packages','controls','file_hits','declared_hits','declarations','units','registry_sha256'})
    need(x['activation']=='blocked' and token(x['registry_sha256'],HEX) and seq(x['packages'],10) and len(x['packages'])==10)
    for key, width in [('packages',5),('controls',6),('file_hits',4),('declared_hits',3),('declarations',3),('units',2)]:
        need(type(x[key]) is list and all(type(r) is list and len(r)==width for r in x[key]))
    for name, old, new, arch, sha in x['packages']:
        need(token(name,NAME) and (old is None or token(old,VER)) and token(new,VER) and arch in ('all','amd64') and token(sha,HEX))
    names = {r[0] for r in x['packages']}
    need(len(names)==10 and 'cloudflared' in names and seq(x['controls'],100) and seq(x['file_hits'],120) and seq(x['units'],32))
    for side, owner, version, member, sha, flags in x['controls']:
        need(side in ('incoming','original') and token(owner, STEM) and token(version, VER) and member in MEMBERS and token(sha,HEX)
             and seq(flags,len(FLAGS)) and flags and all(type(f) is str and f in FLAGS for f in flags))
    for pkg, root, owner, mode in x['file_hits']:
        need(pkg in names and path(root) and token(owner,STEM) and mode in ('await','noawait'))
    need(seq(x['declared_hits'],64))
    for pkg,target,owner in x['declared_hits']:
        need(pkg in names and (path(target) or token(target,NAME)) and token(owner,STEM))
    need(seq(x['declarations'],64))
    for pkg, action, target in x['declarations']:
        need(pkg in names and action in ACTIONS
             and (path(target) or token(target,NAME)))
    for pkg, unit in x['units']:
        need(pkg in names and token(unit,r'[a-zA-Z0-9_.@:+-]{1,128}\.(?:service|timer|socket|path|target)'))


# Both ends match constants, never relay exception text or a child-provided label.
ORIGINAL_REASONS = {
    'status-pin': ('not the accepted original status',),
    'bundle-pin': ('wrong accepted ZIP',),
    'lock': ('unexpected lock member','wrong independent lock','wrong lock count','wrong package names'),
    'zero-inode': ('zero inode directory slot',),
    'dir-layout': ('incomplete or oversized directory listing','malformed directory listing',
                   'duplicate or malformed directory entry','wrong directory ancestry',
                   'not a distinct original directory','bad original directory metadata'),
    'missing-entry': ('missing original dpkg entry',),
    'inode': ('ambiguous inode metadata','inode identity or type mismatch',
              'original control type, alias or limit','original control link or metadata mismatch','short original control read'),
    'registry': ('unsupported trigger registry entry','ambiguous trigger registry entry','incomplete trigger registry',
                 'oversized trigger registry'),
    'identity': ('invalid original package identity','missing trigger owner or ambiguous package stem'),
    'bytes': ('original control byte limit',),
    'owners': ('too many original control owners',),
    'deadline': ('original inspection time limit',),
    'declaration-count': ('original declaration count',),
    'file-count': ('original file count',),
    'declaration': ('unsupported trigger declaration',),
    'slot-helper': ('python3 failed or exceeded cap',),
    'debugfs': ('debugfs diagnostics','debugfs failed or exceeded cap'),
    'other': (),
}


def original_reason(exc):
    if type(exc) is ValueError and len(exc.args)==1 and type(exc.args[0]) is str:
        for code, messages in ORIGINAL_REASONS.items():
            if exc.args[0] in messages:
                return code
    return 'other'
