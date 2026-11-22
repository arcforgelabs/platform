"""Only fixed source-owned stage identifiers may cross the refusal boundary."""
from contextlib import contextmanager

CODES = frozenset('''entry privilege event-read event-json env-route env-repository env-attempt env-identity
 event-flags event-ref event-sha event-repository platform reader-gpgv reader-sfdisk reader-blkid reader-debugfs
 scratch-path scratch-space keyring-archive keyring-cloud workspace receipt internal
 sums-fetch signature-fetch sums-signature sums-pin image-fetch image-pin qcow-header raw-reserve qemu-convert raw-output
 raw-input gpt-copies gpt-inventory gpt-crosscheck gpt-layout bios-probe filesystem-probe filesystem-identity
 root-select fstab-stat fstab-read fstab-record join-root join-boot join-efi join-map
 converter-repository converter-download converter-extract converter-check'''.split())


class Refusal(ValueError):
    def __init__(self, code):
        self.code = code if type(code) is str and code in CODES else 'internal'
        super().__init__(self.code)


@contextmanager
def stage(code):
    if code not in CODES: raise Refusal('internal')
    try:
        yield
    except Refusal:
        raise
    except Exception:
        raise Refusal(code) from None
