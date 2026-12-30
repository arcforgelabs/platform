"""Repair only the approved browser service, leaving its private network intact."""
IDENTITY = FRAGMENT.parent/"stage-2835-identity.socket"
REQUEST = FRAGMENT.parent/"stage-2835-identity@.service"
INSTANCE = REQUEST.name.replace("@.", "@probe.")  # systemctl show needs a concrete instance
BRIDGE = Path("/run/stage-2835-identity.sock")
FETCH = WEB.with_name("stage-2835-identity.mjs")
CLIENT = WEB.with_name("stage-2835-identity-request.py")
UPDATED = WEB.with_name("stage-2835-signed.py")
SIGNED = DROP/"zz-identity.conf"

IDENTITY_DEF = f"""[Unit]
Description=Isolated browser identity lookup
[Socket]
ListenStream={BRIDGE}
SocketUser={USER}
SocketMode=0600
Accept=yes
MaxConnections=4
TriggerLimitIntervalSec=60s
TriggerLimitBurst=60
RemoveOnStop=yes
[Install]
WantedBy=sockets.target
"""
REQUEST_DEF = f"""[Unit]
Description=Verify one Access identity
[Service]
DynamicUser=yes
ExecStart=/usr/bin/python3 -I -B {CLIENT}
StandardInput=socket
StandardOutput=socket
StandardError=null
LimitCORE=0
RuntimeMaxSec=12
MemoryMax=96M
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectHome=yes
ProtectSystem=strict
ProtectProc=invisible
InaccessiblePaths=/var/lib/launch-2835
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
"""
SIGNED_DEF = f"""[Unit]
Wants={IDENTITY.name}
After={IDENTITY.name}
[Service]
ExecStart=
ExecStart=/usr/bin/python3 -I -B {UPDATED} serve
LimitCORE=0
"""


def isolated(ctl):
    require(ctl("is-active",DURABLE)==b"active" and ctl("is-enabled",DURABLE)==b"enabled")
    require(ctl("show",DURABLE,"-p","PrivateNetwork","--value")==b"yes")
    require(ctl("show",DURABLE,"-p","User","--value")==USER.encode())
    pid=int(ctl("show",DURABLE,"-p","MainPID","--value"))
    require(pid>1)
    devices=Path(f"/proc/{pid}/net/dev").read_text().splitlines()[2:]
    require([d.split(":")[0].strip() for d in devices]==["lo"])
    require(ctl("show",UNIT,"-p","ActiveState","--value") in (b"inactive",b"failed"))
    return pid


def restore_browser(ctl,created,pid,restarting):
    incomplete=[]
    try:
        if SIGNED in created:
            SIGNED.unlink()
        ctl("daemon-reload")
        require(ctl("show",DURABLE,"-p","DropInPaths","--value")==bytes(RESET)+b" "+bytes(OVERRIDE))
        if restarting:
            ctl("reset-failed",DURABLE)
            ctl("restart",DURABLE)
        restored=isolated(ctl)
        require(restarting or restored==pid)
        probe_socket()
    except BaseException:
        incomplete.append("writer")
    try:
        if IDENTITY in created:
            ctl("disable","--now",IDENTITY.name)
        require(not os.path.lexists(BRIDGE))
        require(not os.path.lexists(IDENTITY.parent/"sockets.target.wants"/IDENTITY.name))
    except BaseException:
        incomplete.append("socket")
    if incomplete:
        raise ValueError("Manual reconciliation required for "+",".join(incomplete))
    for p in reversed(created):
        if p!=SIGNED:
            p.unlink()
    ctl("daemon-reload")
    require(isolated(ctl)==restored)
    probe_socket()


def setup_identity(script,members,client,fetch):
    import ssl
    import stat
    require(os.geteuid()==0 and socket.gethostname()=="prod-gw-brtnrg-01")
    ctl=lambda *args: checked("systemctl",*args,timeout=2460).strip()
    preflight()
    pid=isolated(ctl)
    probe_socket()
    require(ctl("show",DURABLE,"-p","DropInPaths","--value")==bytes(RESET)+b" "+bytes(OVERRIDE))
    prior=browser_script(script,members)
    for path,expected in ((WEB,prior),(FRAGMENT,DEFINITION),(RESET,RESET_UNIT),
                          (OVERRIDE,OVERRIDE_UNIT),(LISTEN,SOCKET_UNIT),(PROXY,PROXY_UNIT)):
        require(path.resolve(strict=True)==path and path.stat().st_uid==0
                and not path.stat().st_mode & 0o022 and path.read_text()==expected)
    for p in (BRIDGE,IDENTITY,REQUEST,SIGNED,FETCH,CLIENT,UPDATED):
        require(not os.path.lexists(p))
    for unit in (IDENTITY.name,INSTANCE):
        require(ctl("show",unit,"-p","LoadState","--value")==b"not-found")
    # No assertion or profile used for connectivity diagnostics.
    team="arcforgelabs.cloudflareaccess.com"
    with socket.create_connection((team,443),timeout=10) as raw:
        with ssl.create_default_context().wrap_socket(raw,server_hostname=team) as secured:
            require(secured.version() in ("TLSv1.2","TLSv1.3"))
    print("Isolated writer and external identity TLS verified.",flush=True)
    marker='subprocess.Popen(CLI+["gateway","--port",PORT]'
    require(prior.count(marker)==1)
    replacement='subprocess.Popen([CLI[0],"--import","'+FETCH.as_uri()+'",*CLI[1:],"gateway","--port",PORT]'
    signed=prior.replace(marker,replacement)
    compile(signed,"<signed-browser>","exec")
    compile(client,"<identity>","exec")
    created=[]
    restarting=False
    def lost(*args):
        raise ConnectionError("disconnected")
    signal.signal(signal.SIGHUP,lost)
    try:
        for p,value in ((FETCH,fetch),(CLIENT,client),(IDENTITY,IDENTITY_DEF),
                        (REQUEST,REQUEST_DEF),(UPDATED,signed)):
            with p.open("x") as stream:
                created.append(p)
                stream.write(value)
                os.fchmod(stream.fileno(),0o640 if p==UPDATED else 0o644)
                if p==UPDATED:
                    os.fchown(stream.fileno(),0,pwd.getpwnam(USER).pw_gid)
        checked("systemd-analyze","verify",str(IDENTITY),str(REQUEST),str(FRAGMENT))
        ctl("daemon-reload")
        for unit in (IDENTITY,REQUEST):
            name=INSTANCE if unit==REQUEST else unit.name
            require(ctl("show",name,"-p","FragmentPath","--value")==bytes(unit))
            require(not ctl("show",name,"-p","DropInPaths","--value"))
        ctl("enable","--now",IDENTITY.name)
        info=BRIDGE.lstat()
        require(stat.S_ISSOCK(info.st_mode) and stat.S_IMODE(info.st_mode)==0o600
                and info.st_uid==pwd.getpwnam(USER).pw_uid)
        # Check the accepted service and its TLS path before touching the writer.
        with socket.socket(socket.AF_UNIX) as test:
            test.settimeout(15)
            test.connect(str(BRIDGE))
            test.sendall(b"health\n")
            require(test.makefile("rb").readline(32)==b"ready\n")
        with SIGNED.open("x") as stream:
            created.append(SIGNED)
            stream.write(SIGNED_DEF)
            os.fchmod(stream.fileno(),0o644)
        checked("systemd-analyze","verify",str(FRAGMENT))
        ctl("daemon-reload")
        require(ctl("show",DURABLE,"-p","DropInPaths","--value")==
                b" ".join(map(bytes,(RESET,OVERRIDE,SIGNED))))
        require(isolated(ctl)==pid)
        restarting=True
        ctl("restart",DURABLE)
        require(isolated(ctl)!=pid and ctl("is-enabled",IDENTITY.name)==b"enabled")
        probe_socket()
        print("History, isolation and browser health verified.",flush=True)
        require(select.select([sys.stdin.buffer],[],[],120)[0])
        require(sys.stdin.buffer.readline(32)==b"confirmed\n")
    except BaseException:
        signal.signal(signal.SIGHUP,signal.SIG_IGN)
        restore_browser(ctl,created,pid,restarting)
        raise
