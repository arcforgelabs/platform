"""Local browser origin. The host never listens on a TCP port for this job."""
WEB = Path("/usr/local/lib/stage-2835-web.py")
SOCK = Path("/run/stage-2835-web.sock")
LISTEN = FRAGMENT.parent/"stage-2835-web.socket"
PROXY = LISTEN.with_suffix(".service")
DROP = FRAGMENT.parent/(DURABLE+".d")
OVERRIDE = DROP/"web.conf"
PROXY_BIN = "/usr/lib/systemd/systemd-socket-proxyd"

SOCKET_UNIT = f"""[Unit]
Description=Root-only browser socket for stage 2835
[Socket]
ListenStream={SOCK}
SocketMode=0600
RemoveOnStop=yes
[Install]
WantedBy=sockets.target
"""
PROXY_UNIT = f"""[Unit]
Description=Relay into isolated stage 2835
BindsTo={DURABLE}
After={DURABLE}
JoinsNamespaceOf={DURABLE}
[Service]
PrivateNetwork=yes
DynamicUser=yes
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
InaccessiblePaths=/var/lib/launch-2835
ExecStart={PROXY_BIN} 127.0.0.1:19379
"""
OVERRIDE_UNIT = f"""[Service]
ExecStart=
ExecStart=/usr/bin/python3 -I -B {WEB} serve
"""


def web_config(members):
    require(len(members)==1)
    origin="https://brtnrg.arcforge.space"
    return {"gateway":{"mode":"local","bind":"loopback","port":19379,
            "publicOrigin":origin, "controlUi":{"allowedOrigins":[origin]},
            "trustedProxies":["127.0.0.1"],
            "auth":{"mode":"trusted-proxy","identityScopes":{members[0]:["operator.admin"]},
                    "trustedProxy":{"allowUsers":members,"allowLoopback":True,
                                    "userHeader":"cf-access-authenticated-user-email",
                                    "requiredHeaders":["cf-access-jwt-assertion"],
                                    "deviceAutoApprove":{"enabled":True,"scopes":[
                                        "operator.read","operator.write","operator.approvals","operator.questions"]}}}},
            "channels":{}, "cron":{"enabled":False}, "tools":{"deny":["*"]}}


def browser_script(script, members):
    # Only the unprivileged process writes its PrivateTmp. Preserve the original config.
    marker = "    primary = service_primary()\n"
    path = 'str(STATE/"openclaw.json")'
    require(script.count(marker)==1 and script.count(path)==1)
    body = marker + """    config = Path(tempfile.mkdtemp())/"web.json"
    with config.open("x") as stream:
        json.dump(""" + repr(web_config(members)) + """,stream)
"""
    script = script.replace(marker,body).replace(path,"str(config)")
    start = script.index("            if subprocess.run(CLI+")
    end = script.index("            continue",start)
    # The private CLI cannot impersonate an authenticated browser.
    script = script[:start] + '''            import http.client
            conn = http.client.HTTPConnection("127.0.0.1",int(PORT),timeout=5)
            try:
                conn.request("GET","/healthz")
                if conn.getresponse().status == 200:
                    break
            finally:
                conn.close()
        except OSError:
''' + script[end:]
    compile(script,"<isolated-browser>","exec")
    return script


def probe_socket():
    import stat
    info = SOCK.lstat()
    require(stat.S_ISSOCK(info.st_mode) and info.st_uid==0 and stat.S_IMODE(info.st_mode)==0o600)
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(20)
        client.connect(str(SOCK))
        client.sendall(b"GET /healthz HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
        require(client.makefile("rb").readline(128).startswith(b"HTTP/1.1 200 "))


def install_web(script,members):
    require(os.geteuid()==0 and socket.gethostname()=="prod-gw-brtnrg-01")
    pid=current_launch()
    require(os.access(PROXY_BIN,os.X_OK))
    for path, expected in ((HELPER,script),(FRAGMENT,DEFINITION)):
        require(path.resolve(strict=True)==path and path.stat().st_uid==0
                and not path.stat().st_mode & 0o022 and path.read_text()==expected)
    require(LINK.is_symlink() and LINK.resolve()==FRAGMENT)
    ctl=lambda *args: checked("systemctl",*args,timeout=2460).strip()
    require(ctl("is-active","cloudflared.service")==b"active")
    require(ctl("show","cloudflared.service","-p","User","--value") in (b"",b"root"))
    require(ctl("show",DURABLE,"-p","ActiveState","--value")==b"inactive")
    require(not ctl("show",DURABLE,"-p","DropInPaths","--value"))
    for unit in (LISTEN.name,PROXY.name):
        require(ctl("show",unit,"-p","LoadState","--value")==b"not-found")
    moved=SCRIPT.with_suffix(".private")
    for item in (DROP,SOCK,WEB,LISTEN,PROXY,moved):
        require(not os.path.lexists(item))
    body=browser_script(script,members)
    print("Private writer verified.",flush=True)
    created=[]
    def lost(*args):
        raise ConnectionError("approval lost")
    signal.signal(signal.SIGHUP,lost)
    try:
        for path,value in ((WEB,body),(LISTEN,SOCKET_UNIT),(PROXY,PROXY_UNIT)):
            with path.open("x") as f:
                created.append(path)
                f.write(value)
                os.fchmod(f.fileno(),0o644 if path!=WEB else 0o640)
                if path==WEB:
                    os.fchown(f.fileno(),0,pwd.getpwnam(USER).pw_gid)
        checked("systemd-analyze","verify",str(PROXY),str(LISTEN))
        require(current_launch()==pid)
        ctl("stop",UNIT)
        require(ctl("show",UNIT,"-p","ActiveState","--value")==b"inactive")
        SCRIPT.rename(moved)
        DROP.mkdir()
        with OVERRIDE.open("x") as f:
            created.append(OVERRIDE)
            f.write(OVERRIDE_UNIT)
        ctl("daemon-reload")
        require(ctl("show",DURABLE,"-p","DropInPaths","--value")==bytes(OVERRIDE))
        for unit in (LISTEN,PROXY):
            require(ctl("show",unit.name,"-p","FragmentPath","--value")==bytes(unit))
            require(not ctl("show",unit.name,"-p","DropInPaths","--value"))
        ctl("start",DURABLE)
        ctl("enable","--now",LISTEN.name)
        probe_socket()
        for unit in (LISTEN.name,DURABLE):
            require(ctl("is-active",unit)==b"active" and ctl("is-enabled",unit)==b"enabled")
        print("History and isolated socket verified.",flush=True)
        require(select.select([sys.stdin.buffer],[],[],120)[0])
        require(sys.stdin.buffer.readline(32)==b"confirmed\n")
    except BaseException:
        signal.signal(signal.SIGHUP,signal.SIG_IGN)
        if moved.exists():
            if LISTEN in created:
                subprocess.run(["systemctl","disable","--now",LISTEN.name],stdout=subprocess.DEVNULL)
                subprocess.run(["systemctl","stop",PROXY.name],stdout=subprocess.DEVNULL)
            ctl("stop",DURABLE)
        for path in reversed(created):
            path.unlink()
        if moved.exists():
            ctl("daemon-reload")
            require(not ctl("show",DURABLE,"-p","DropInPaths","--value"))
            ctl("start",DURABLE)
            require(ctl("is-active",DURABLE)==b"active")
        raise
