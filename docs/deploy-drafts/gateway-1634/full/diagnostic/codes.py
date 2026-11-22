"""Closed diagnostic vocabulary; no fallback to exception text, logs or caller strings."""
import re

PREFIX = b'ADMISSION_1634_DIAG '
MESSAGES = {
    'not the rehearsal guest': 'identity', 'wrong guest identity': 'release-identity',
    'private namespace': 'namespace', 'private root': 'root-view',
    'unexpected network interface': 'network-device', 'unexpected virtio device': 'virtio-device',
    'unexpected block device': 'block-device', 'unexpected seed device': 'seed-device',
    'invalid mount record': 'mount-format', 'subtree mount': 'mount-subtree',
    'unexpected disk mount': 'mount-disk', 'unexpected mount': 'mount-policy',
    'missing guest root mount': 'mount-root', 'nonlocal NSS hosts policy': 'nss-policy',
    'external resolver': 'resolver-address', 'unexpected resolver configuration': 'resolver-policy',
    'guest evidence unavailable or invalid': 'evidence-unavailable',
}
# Fixed wire vocabulary; never serialize a traceback, OS error, path, namespace value or errno.
INPUTS = frozenset(('uid effective-uid system machine hostname release dmi init-name root-compare '
    'interfaces loopback-type virtio-list virtio-type block-list loop-size system-disk-ro seed-disk-ro '
    'seed-compare mountinfo nss-read resolver-read resolver-parse namespace-mnt namespace-net '
    'namespace-pid namespace-user namespace-uts root-dev boot-dev efi-dev').split())
REASONS = (frozenset(MESSAGES.values()) - {'evidence-unavailable'}) | {'input-'+s for s in INPUTS} | {
    'mounts-match', 'mount-check-refused', 'unclassified', 'operator-present', 'host-key-present', 'identity-unavailable', 'no-refusal',
    'nss-file', 'nss-format', 'nss-unreadable', 'nss-and-resolver-address', 'nss-and-resolver-policy',
    'nss-and-resolver-unavailable', 'nss-and-operator-present', 'nss-and-host-key-present',
    'nss-and-identity-unavailable', 'nss-preparation-not-run',
}


def line(nonce, reason):
    if not re.fullmatch('[0-9a-f]{32}', nonce) or reason not in REASONS:
        raise ValueError('invalid diagnostic envelope')
    return PREFIX + nonce.encode('ascii') + b' ' + reason.encode('ascii')


def parse(raw, nonce):
    if type(raw) is not bytes or not 0<len(raw)<=1048576 or raw.count(PREFIX)!=1:
        raise ValueError('missing or ambiguous diagnostic')
    m=re.search(rb'(?:^|\n)('+PREFIX+rb'[a-f0-9]{32} ([a-z-]{1,64}))\r?\n',raw)
    if m is None or m[1]!=line(nonce,m[2].decode('ascii')):
        raise ValueError('malformed or unbound diagnostic')
    return {'reason': m[2].decode('ascii')}
