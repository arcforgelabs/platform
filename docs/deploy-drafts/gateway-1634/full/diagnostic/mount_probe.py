"""Check the expected partitions in a disposable guest. Do not run the role."""
import os
from pathlib import Path
import sys

ROOT = Path('/run/admission-diagnostic-1634')
if __name__ == '__main__':
    if (not sys.flags.isolated or len(sys.argv) != 1 or Path(__file__) != ROOT/'probe.py' or
            os.getuid() != os.geteuid() or os.getuid() != 0):
        raise SystemExit(1)
    sys.path.insert(0, str(ROOT))
if __name__ == "__main__":
    import admission
else:
    import mount_admission as admission
import codes


def observe():
    try:
        admission._check_guest_disks()
    except admission.AdmissionError as exc:
        return codes.MESSAGES.get(exc.args[0], 'mount-check-refused')
    except (OSError, ValueError):
        return 'mount-check-refused'
    return 'mounts-match'


def main():
    packet = b'\n' + codes.line((ROOT/'challenge').read_text(), observe()) + b'\n'
    fd = os.open('/dev/ttyS0', os.O_WRONLY | os.O_NOCTTY | os.O_CLOEXEC)
    try:
        if os.write(fd, packet) != len(packet):
            raise OSError('short receipt')
    finally:
        os.close(fd)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        raise SystemExit(1) from None
