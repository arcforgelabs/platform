"""Attended Windows sender for the one approved offline file. Never start unattended."""
import os
from pathlib import Path
import re
import subprocess
import sys
import threading

ROOT = "/root/.local/state/staff-2835"
ARCHIVE = ROOT + "/verified-final/snapshot.tar.gz"
EXPECTED = "e0cae209028d90c5ed67abec63289f9b81be6eac0ed448ddbc7f5605d12471d7"
SIZE = 3979014109
PIECE = 64 * 1024**2
JOURNALS = ("stage-2835-part1", "stage-2835-part2")
WSL = ["wsl.exe", "-d", "Ubuntu", "--exec"]
PYTHON = WSL + ["/usr/bin/python3"]

# Run entirely in Ubuntu. Only sealed bytes cross the workstation pipe.
SEAL = """
import hashlib, subprocess, sys
archive, age, recipient, prefix, expected = sys.argv[1:6]
offset, size, piece = map(int, sys.argv[6:])
digest = hashlib.sha256()
with open(archive, "rb") as source:
    while source.tell() < offset:
        data = source.read(min(offset - source.tell(), 1024**2))
        if not data:
            sys.exit(1)
        digest.update(data)
    if digest.hexdigest() != prefix:
        sys.exit(1)
    while source.tell() < size:
        n = min(piece, size - source.tell())
        data = source.read(n)
        if len(data) != n:
            sys.exit(1)
        digest.update(data)
        if source.tell() == size and (source.read(1) or digest.hexdigest() != expected):
            sys.exit(1)
        sealed = subprocess.check_output([age, "-r", recipient], input=data)
        if len(sealed) != n + 184 + 16*((n + 65535)//65536):
            sys.exit(1)
        sys.stdout.buffer.write(sealed)
        sys.stdout.buffer.flush()
    if source.read(1) or digest.hexdigest() != expected:
        sys.exit(1)
"""


def frames(source, sink, length):
    left = length
    while left:
        count = min(left, 65536)
        chunk = source.read(count)
        if len(chunk) != count:
            raise ValueError("short encrypted file")
        left -= count
        # Tilde introduces OpenSSH escapes even on a raw remote terminal.
        escaped = chunk.replace(b"}", b"}]").replace(b"~", b"}^")
        sink.write(f"{len(escaped):06d}".encode("ascii") + escaped)
    sink.flush()


def upload(ssh, recipient, completed, prefix):
    total = (SIZE + PIECE - 1)//PIECE
    if not 0 <= completed < total:
        raise ValueError("invalid checkpoint")
    offset = completed * PIECE
    cmd = PYTHON + ["-I", "-c", SEAL, ARCHIVE, ROOT+"/tools/usr/bin/age",
                 recipient, prefix, EXPECTED, str(offset), str(SIZE), str(PIECE)]
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    try:
        for index in range(completed, total):
            n = min(PIECE, SIZE - index * PIECE)
            frames(proc.stdout, ssh.stdin, n + 184 + 16*((n + 65535)//65536))
            print(f"Sent piece {index + 1} of {total}.", flush=True)
        if proc.stdout.read(1) or proc.wait(timeout=30):
            raise ValueError("checkpoint or encryption failed")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        proc.stdout.close()


def read_result(stream, receipts):
    # An interrupted remote PTY can echo queued frames. Keep the return
    # pipe drained while writing, never log echoed data or buffer the stream.
    while line := stream.readline(2048):
        if re.fullmatch(rb"Offline only\. Counts for comparison, not permission to switch:( [0-9]+){14}",line.strip()):
            if len(receipts) < 2:
                receipts.append(line.strip())


def send(sha, journal):
    if (os.name != "nt" or journal not in JOURNALS or not re.fullmatch("[0-9a-f]{40}", sha)
            or not re.fullmatch("[0-9a-f]{64}", EXPECTED) or not 10**9 < SIZE < 12*1024**3):
        raise ValueError("reviewed file and installed commit required")
    if subprocess.check_output(WSL + ["/usr/bin/sha256sum", ARCHIVE]).decode().split()[0] != EXPECTED:
        raise ValueError("workstation archive mismatch")
    launcher = Path.home()/".ssh/gateway-ssh.ps1"
    cmd = ["pwsh.exe","-NoProfile","-File",str(launcher),"-Purpose","#2835 Offline file",
           "-Data","One sealed file to brtnrg-01","-RemoteCommand",
           "sudo -n /usr/local/sbin/platform-role-direct stage-restore "+sha+" "+journal]
    ssh = subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    timer = threading.Timer(7200, ssh.kill)
    timer.start()
    try:
        receipts = []
        while line := ssh.stdout.readline(2048):
            if len(line) >= 2048:
                raise ValueError("unexpected output")
            match = re.fullmatch(rb"Ready for sealed file (age1[a-z0-9]{58}) (0|[1-9][0-9]?) ([0-9a-f]{64})",
                                 line.rstrip(b"\r\n"))
            if line.lstrip().startswith(b"Ready for sealed file"):
                if not match or (journal == JOURNALS[0] and match[2] != b"0"):
                    raise ValueError("unexpected checkpoint")
                # Lock waits and approval must not consume the transfer budget.
                timer.cancel()
                timer.join()
                timer = threading.Timer(4 * 60 * 60, ssh.kill)
                timer.start()
                recipient = match[1].decode("ascii")
                print("Destination ready. Sealing and sending the approved archive.",flush=True)
                reader = threading.Thread(target=read_result, args=(ssh.stdout, receipts), daemon=True)
                reader.start()
                upload(ssh, recipient, int(match[2]), match[3].decode("ascii"))
                reader.join()
                break
            # The workstation launcher and Staff instructions stay in the private terminal.
            sys.stdout.buffer.write(line)
            sys.stdout.buffer.flush()
        if ssh.wait(timeout=30) or len(receipts) != 1:
            raise ValueError("missing or ambiguous restore receipt")
        print(receipts[0].decode(), flush=True)
    finally:
        timer.cancel()
        if ssh.poll() is None:
            ssh.stdin.close()
            ssh.kill()
            ssh.wait()


if __name__ == "__main__":
    try:
        commit, journal = sys.argv[1:]
        send(commit, journal)
    except (OSError,ValueError,subprocess.SubprocessError):
        sys.exit("Stopped. Reconcile both journals and destination before further action.")
