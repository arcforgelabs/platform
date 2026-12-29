"""One private start from the authenticated, immutable offline point."""
import base64
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import shutil
import socket
import signal
import select
import sqlite3
import subprocess
import sys
import tempfile
import time

USER = "private2835"
HOME = Path("/var/lib/private-2835")
COPY = HOME / "verified"
STATE = COPY / "snapshot/state"
TOOLS = HOME / "dependencies"
NODE = HOME / "node-v24.24.0-linux-x64/bin"
CLI = [str(NODE/"node"), str(HOME/"app/node_modules/openclaw/openclaw.mjs")]
UNIT = "stage-2835-private.service"
SCRIPT = Path("/run/stage-2835-private.py")
PORT = "19379"
home = HOME  # disposable SQLite checks in the shared inventory verifier


def require(ok):
    if not ok:
        raise ValueError("private startup precondition failed")


def checked(*cmd, timeout=900):
    return subprocess.check_output(cmd, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   timeout=timeout)


def download(url, path, digest):
    checked("/usr/bin/curl", "--proto", "=https", "--fail", "--silent", "--show-error",
            "--retry", "2", "--output", str(path), url)
    with path.open("rb") as f:
        require(hashlib.file_digest(f, "sha512" if len(digest) == 64 else "sha256").digest() == digest)


def install():
    require(not os.path.lexists(COPY))
    TOOLS.mkdir(mode=0o700)
    prepare(TOOLS)
    download("https://nodejs.org/dist/v24.24.0/node-v24.24.0-linux-x64.tar.xz", HOME/"node.tar.xz",
             bytes.fromhex("e18f625c59096773a08eabc889e41a9b44a265478ca3ad36441b66f8216dde17"))
    checked("/usr/bin/tar", "-xJf", "node.tar.xz")
    download("https://registry.npmjs.org/openclaw/-/openclaw-2026.12.17.tgz", HOME/"runtime.tgz",
             base64.b64decode("UnEfFQuaYms7DV8h7JqOp11KeHwE+UB/4SQ9OhVjkpTs9ENOcRTYL5CMfA9urCJ8zCv7ymj174O63U52RzyXJg=="))
    os.environ["PATH"] = str(NODE)+":/usr/bin:/bin"
    checked(str(NODE/"npm"), "install", "--prefix", str(HOME/"app"), "--ignore-scripts",
            "--no-audit", "--no-fund", "--loglevel=error", str(HOME/"runtime.tgz"))
    require(checked(*CLI, "--version").startswith(b"OpenClaw 2026.12.17 "))
    COPY.mkdir(mode=0o700)


def configure(state):
    root = state/"agents"
    names = sorted(p.name for p in root.iterdir() if p.is_dir())
    require(len(names) == 2 and all(re.fullmatch("[a-z][a-z0-9-]{0,62}", name) for name in names))
    primary, = [name for name in names if (root/name/"agent/codex-home/thread_history_1.sqlite").is_file()]
    agents = [{"id": name, "default": name == primary, "agentDir": str(root/name/"agent"),
               "workspace": str(state/("workspace-main" if name == primary else "workspace-"+name))}
              for name in names]
    config = {"agents": {"list": agents}, "channels": {}, "cron": {"enabled": False},
              "gateway": {"mode": "local", "bind": "loopback", "port": int(PORT),
                          "auth": {"mode": "token", "token": secrets.token_hex(32)}}}
    with (state/"openclaw.json").open("x") as f:
        json.dump(config, f)
    return primary


def serve():
    require({name for _, name in socket.if_nameindex()} == {"lo"})
    notify = os.environ.pop("NOTIFY_SOCKET")
    inspect(COPY)
    require(repair(STATE, TOOLS) == 6)
    primary = configure(STATE)
    env = {"HOME": str(HOME), "PATH": str(NODE)+":/usr/bin:/bin", "LANG": "C.UTF-8",
           "OPENCLAW_STATE_DIR": str(STATE), "OPENCLAW_CONFIG_PATH": str(STATE/"openclaw.json"),
           "OPENCLAW_SKIP_CHANNELS": "1", "OPENCLAW_SKIP_CRON": "1",
           "OPENCLAW_SKIP_GMAIL_WATCHER": "1", "OPENCLAW_SKIP_BROWSER_CONTROL_SERVER": "1",
           "OPENCLAW_SKIP_STARTUP_MODEL_PREWARM": "1"}
    gateway = subprocess.Popen(CLI+["gateway","--port",PORT], env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(24):
        time.sleep(5)
        require(gateway.poll() is None)
        if subprocess.run(CLI+["gateway","status","--require-rpc","--port",PORT], env=env,
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          timeout=60).returncode == 0:
            break
    else:
        raise ValueError("gateway did not answer")
    require(gateway.poll() is None)
    require(json.loads((STATE/"openclaw.json").read_text())["cron"]["enabled"] is False)
    require((STATE/"agents"/primary/"agent/openclaw-agent.sqlite").is_file())
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as channel:
        channel.sendto(b"READY=1", "\0"+notify[1:] if notify.startswith("@") else notify)
    gateway.wait()
    raise RuntimeError("gateway exited")


def copy_state():
    # Neither the archive writer nor its reader ever runs as root.
    source = ["/usr/sbin/runuser","-u","stage2835","--","/usr/bin/tar",
              "-C","/var/lib/stage-2835/offline","-cf","-","."]
    sink = ["/usr/sbin/runuser","-u",USER,"--","/usr/bin/tar",
            "-C",str(COPY),"--no-same-owner","-xf","-"]
    with subprocess.Popen(source, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as writer:
        try:
            subprocess.run(sink, stdin=writer.stdout, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, check=True, timeout=1200)
        finally:
            writer.stdout.close()
        require(writer.wait(timeout=30) == 0)


def start(source):
    require(os.getuid() == 0 and socket.gethostname() == "prod-gw-brtnrg-01")
    require(not any(os.path.lexists(p) for p in (HOME, SCRIPT, "/home/deploy", "/home/openclaw")))
    require(shutil.disk_usage("/var/lib").free > 30*1024**3)
    require(checked("systemctl","show",UNIT,"-p","LoadState","--value").strip() == b"not-found")
    require(pwd.getpwnam("stage2835").pw_shell == "/usr/sbin/nologin")
    if not all(shutil.which(x) for x in ("git","xz","curl")):
        os.environ.update(DEBIAN_FRONTEND="noninteractive", NEEDRESTART_MODE="l")
        checked("apt-get","update")
        checked("apt-get","install","-y","--no-install-recommends","git","xz-utils","curl")
    checked("/usr/sbin/useradd","--system","--create-home","--home-dir",str(HOME),
            "--shell","/usr/sbin/nologin","--user-group",USER)
    HOME.chmod(0o700)
    with SCRIPT.open("x") as f:
        f.write(source)
    SCRIPT.chmod(0o644)
    props = ["User="+USER,"WorkingDirectory="+str(HOME),"PrivateTmp=yes","NoNewPrivileges=yes",
             "ProtectSystem=strict","ReadWritePaths="+str(HOME),"ProtectHome=yes",
             "InaccessiblePaths=-/run/user -/run/dbus -/run/docker.sock -/run/systemd/private",
             "StandardOutput=null","StandardError=null","UMask=0077","PrivateDevices=yes"]
    launch = ["/usr/bin/systemd-run","--setenv=HOME="+str(HOME), *("--property="+x for x in props)]
    python = ["/usr/bin/python3","-I","-B",str(SCRIPT)]
    print("Preparing pinned runtime and project dependencies.",flush=True)
    checked(*launch,"--wait","--collect","--unit=stage-2835-install.service",
            "--property=RuntimeMaxSec=1800",*python,"install",timeout=1850)
    print("Copying the preserved offline state.",flush=True)
    copy_state()
    print("Checking inventory, repairing links and starting privately.",flush=True)
    confirm_start(launch, python)


def confirm_start(launch, python):
    def disconnected(*args):
        raise ConnectionError("lost gateway")
    signal.signal(signal.SIGHUP, disconnected)
    try:
        checked(*launch,"--unit="+UNIT,"--property=Type=notify","--property=NotifyAccess=main",
                "--property=TimeoutStartSec=2400","--property=PrivateNetwork=yes",
                *python,"serve",timeout=2460)
        status = checked("systemctl","show",UNIT,"-p","ActiveState","-p","SubState","-p","PrivateNetwork")
        require({b"ActiveState=active",b"SubState=running",b"PrivateNetwork=yes"} <= set(status.splitlines()))
        print("Private gateway active. Inventory verified, six links resolved, RPC ready, network isolated.",flush=True)
        require(select.select([sys.stdin.buffer], [], [], 60)[0])
        require(sys.stdin.buffer.readline(32) == b"confirmed\n")
    except Exception:
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        checked("systemctl","stop",UNIT)
        require(checked("systemctl","show",UNIT,"-p","ActiveState","--value").strip() in (b"inactive",b"failed"))
        raise

def main():
    require(os.geteuid() == pwd.getpwnam(USER).pw_uid != 0 and Path.cwd() == HOME)
    os.umask(0o077)
    if sys.argv[1:] == ["install"]:
        install()
    elif sys.argv[1:] == ["serve"]:
        serve()
    else:
        raise ValueError("unknown phase")
