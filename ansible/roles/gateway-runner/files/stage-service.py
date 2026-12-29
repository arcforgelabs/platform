"""Persist the existing isolated launch at the next boot. No second writer."""
from pathlib import Path
import os
import pwd
import select
import signal
import sys

DURABLE = "stage-2835-persistent.service"
FRAGMENT = Path("/etc/systemd/system") / DURABLE
HELPER = Path("/usr/local/lib/stage-2835-persistent.py")
LINK = FRAGMENT.parent/"multi-user.target.wants"/DURABLE

DEFINITION = """[Unit]
Description=Private OpenClaw runtime for stage 2835
After=local-fs.target
ConditionPathExists=!/run/stage-2835-launch.py
RequiresMountsFor=/var/lib/launch-2835
StartLimitIntervalSec=900
StartLimitBurst=3

[Service]
Type=notify
NotifyAccess=main
TimeoutStartSec=2400
User=launch2835
WorkingDirectory=/var/lib/launch-2835
Environment=HOME=/var/lib/launch-2835
ExecStart=/usr/bin/python3 -I -B /usr/local/lib/stage-2835-persistent.py serve
Restart=on-failure
RestartSec=30
KillMode=control-group
PrivateNetwork=yes
PrivateTmp=yes
NoNewPrivileges=yes
PrivateDevices=yes
ProtectSystem=strict
ProtectHome=yes
ReadWritePaths=/var/lib/launch-2835
InaccessiblePaths=/var/lib/launch-2835/retained-machine -/run/user -/run/dbus -/run/docker.sock -/run/systemd/private
UMask=0077
StandardOutput=null
StandardError=null

[Install]
WantedBy=multi-user.target
"""


def current_launch():
    preflight()
    info = pwd.getpwnam(USER)
    require(info.pw_uid != 0 and info.pw_dir == str(HOME) and info.pw_shell == "/usr/sbin/nologin")
    require(HOME.resolve(strict=True) == HOME and HOME.stat().st_uid == info.pw_uid)
    require(SCRIPT.is_file() and not SCRIPT.is_symlink() and SCRIPT.stat().st_uid == 0)
    props = checked("systemctl","show",UNIT,"-p","ActiveState","-p","SubState","-p","PrivateNetwork",
                    "-p","User","-p","Transient","-p","MainPID").splitlines()
    require({b"ActiveState=active",b"SubState=running",b"PrivateNetwork=yes",
             b"User=launch2835",b"Transient=yes"} <= set(props))
    pid, = [int(row.split(b"=")[1]) for row in props if row.startswith(b"MainPID=")]
    require(pid > 1)
    return pid


def persist(script):
    require(os.geteuid()==0 and socket.gethostname()=="prod-gw-brtnrg-01")
    pid=current_launch()
    require(checked("systemctl","show",DURABLE,"-p","LoadState","--value").strip()==b"not-found")
    require(not any(os.path.lexists(p) for p in (HELPER, FRAGMENT, LINK)))
    require(checked("systemctl","get-default").strip() in (b"multi-user.target",b"graphical.target"))
    print("Verified active private service.",flush=True)
    def disconnected(*args):
        raise ConnectionError("gateway disconnected")
    require(HELPER.parent.resolve(strict=True)==HELPER.parent and HELPER.parent.stat().st_uid==os.getuid() and not HELPER.parent.stat().st_mode & 0o022)
    previous=signal.signal(signal.SIGHUP,disconnected)
    created=[]
    try:
        for path,data in ((HELPER,script),(FRAGMENT,DEFINITION)):
            with path.open("x") as file:
                created.append(path)
                file.write(data)
                os.fchmod(file.fileno(),0o644)
                file.flush()
                os.fsync(file.fileno())
        checked("systemd-analyze","verify",str(FRAGMENT))
        checked("systemctl","daemon-reload")
        require(checked("systemctl","show",DURABLE,"-p","FragmentPath","--value").strip()==bytes(FRAGMENT))
        require(not checked("systemctl","show",DURABLE,"-p","DropInPaths","--value").strip())
        # Verify as the service account. Only the old service can write this boot.
        checked("systemd-run","--quiet","--wait","--collect","--property=User="+USER,
                "--property=WorkingDirectory="+str(HOME),"--property=PrivateNetwork=yes",
                "--property=ProtectSystem=strict","--property=NoNewPrivileges=yes",
                "--property=ProtectHome=yes","--property=PrivateTmp=yes",
                "--property=InaccessiblePaths="+str(HOME/"retained-machine"),
                "--property=StandardError=null","--property=StandardOutput=null",
                "/usr/bin/python3","-I","-B",str(HELPER),"verify",timeout=120)
        checked("systemctl","enable",DURABLE)
        require(LINK.is_symlink() and LINK.resolve(strict=True)==FRAGMENT)
        require(checked("systemctl","is-enabled",DURABLE).strip()==b"enabled")
        require(checked("systemctl","show",DURABLE,"-p","ActiveState","--value").strip()==b"inactive")
        require(current_launch()==pid)
        print("Automatic private startup enabled. Existing writer unchanged.",flush=True)
        require(select.select([sys.stdin.buffer],[],[],60)[0])
        require(sys.stdin.buffer.readline(32)==b"confirmed\n")
    except BaseException:
        signal.signal(signal.SIGHUP,signal.SIG_IGN)
        if FRAGMENT in created and LINK.is_symlink() and LINK.resolve()==FRAGMENT:
            LINK.unlink()
        for path in reversed(created):
            path.unlink()
        checked("systemctl","daemon-reload")
        require(current_launch()==pid and not os.path.lexists(LINK))
        raise
    finally:
        signal.signal(signal.SIGHUP,previous)
