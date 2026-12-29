"""Attended Windows sender for the one approved offline file. Never start unattended."""
import base64
import os
from pathlib import Path
import re
import subprocess
import sys
import threading

ROOT = "/root/.local/state/staff-2835"
ARCHIVE = ROOT + "/verified-final/snapshot.tar.gz"
EXPECTED = "e0cae209028d90c5ed67abec63289f9b81be6eac0ed448ddbc7f5605d12471d7"
SIZE = 3979985733
WSL = ["wsl.exe", "-d", "Ubuntu", "--exec"]


def frames(source, sink, length):
    left = length
    while left:
        count = min(left, 3*65536)
        chunk = source.read(count)
        if len(chunk) != count:
            raise ValueError("short encrypted file")
        left -= count
        if not left and source.read(1):
            raise ValueError("unexpected encrypted size")
        sink.write(base64.b64encode(chunk))
    sink.flush()


def send(sha):
    if (os.name != "nt" or not re.fullmatch("[0-9a-f]{40}", sha)
            or not re.fullmatch("[0-9a-f]{64}", EXPECTED) or not 10**9 < SIZE < 12*1024**3):
        raise ValueError("reviewed file and installed commit required")
    if subprocess.check_output(WSL + ["/usr/bin/sha256sum", ARCHIVE]).decode().split()[0] != EXPECTED:
        raise ValueError("workstation archive mismatch")
    launcher = Path.home()/".ssh/gateway-ssh.ps1"
    cmd = ["pwsh.exe","-NoProfile","-File",str(launcher),"-Purpose","#2835 Offline file",
           "-Data","One sealed file to brtnrg-01","-RemoteCommand",
           "sudo -n /usr/local/sbin/platform-role-direct stage-restore "+sha+" stage-2835-file"]
    ssh = subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    timer = threading.Timer(7200, ssh.kill)
    timer.start()
    try:
        sent = receipt = False
        while line := ssh.stdout.readline(2048):
            if len(line) >= 2048:
                raise ValueError("unexpected output")
            match = re.fullmatch(rb"Ready for sealed file (age1[a-z0-9]{58})",line.strip())
            if match and not sent:
                # Lock waits and approval must not consume the transfer budget.
                timer.cancel()
                timer.join()
                timer = threading.Timer(4 * 60 * 60, ssh.kill)
                timer.start()
                recipient = match[1].decode("ascii")
                print("Destination ready. Sealing and sending the approved archive.",flush=True)
                proc = subprocess.Popen(WSL+[ROOT+"/tools/usr/bin/age","-r",recipient,ARCHIVE],
                                        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE)
                try:
                    frames(proc.stdout,ssh.stdin,SIZE)
                    if proc.wait(timeout=30):
                        raise ValueError("encryption failed")
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()
                sent = True
            elif not sent:
                # The workstation launcher and Staff instructions stay in the private terminal.
                sys.stdout.buffer.write(line)
                sys.stdout.buffer.flush()
            elif re.fullmatch(rb"Offline only\. Counts for comparison, not permission to switch:( [0-9]+){14}",line.strip()):
                receipt = True
                print(line.decode().strip(),flush=True)
        if ssh.wait(timeout=30) or not sent or not receipt:
            raise ValueError("missing restore receipt")
    finally:
        timer.cancel()
        if ssh.poll() is None:
            ssh.stdin.close()
            ssh.kill()
            ssh.wait()


if __name__ == "__main__":
    try:
        commit, = sys.argv[1:]
        send(commit)
    except (OSError,ValueError,subprocess.SubprocessError):
        sys.exit("Stopped. Reconcile both journals and destination before further action.")
