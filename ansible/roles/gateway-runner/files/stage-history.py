"""One isolated roster and paused schedule restoration on a copy."""
PREVIOUS=HOME/"history-2835"
PREVIOUS_MASK=DROP/"zz-mask.conf"
OTHER=HOME/"history-fixed-2835"
OLD_WORKER=WEB.with_name("stage-2835-data.py")
WORKER=WEB.with_name("stage-2835-fixed.py")
ROSTER=WEB.with_name("stage-2835-roster.py")
MASK=DROP/"zz-mask2.conf"
HOLD=DROP/"zz-pending.conf"
PERMIT=Path("/run/stage-2835-attended")
MASK_DEF=f"[Service]\nInaccessiblePaths=-{OTHER}\n"
HOLD_DEF=f"[Unit]\nConditionPathExists={PERMIT}\n"
HISTORY=DROP/"zzz-history.conf"
HISTORY_DEF=f"""[Service]
ExecStart=
ExecStart=/usr/bin/python3 -I -B {ROSTER} serve
"""


def roster_script(signed,members):
    marker="json.dump("+repr(web_config(members))+",stream)"
    require(signed.count(marker)==1)
    return signed.replace(marker,'''profile = {"default": True, "name": primary.capitalize(),
                   "workspace": str(STATE/"workspace-main"),
                   "agentDir": str(STATE/"agents"/primary/"agent"),
                   "identity": {"name": primary.capitalize(), "avatar": "avatars/avatar.jpg"}}
        settings = '''+repr(web_config(members))+'''
        settings["agents"]={"entries":{primary:profile}}
        json.dump(settings,stream)''')


def worker(action):
    args=("User="+USER,"PrivateNetwork=yes","PrivateTmp=yes","ProtectSystem=strict",
          "ReadWritePaths="+str(HOME),"ReadOnlyPaths="+str(HOME/"retained-machine"),
          "NoNewPrivileges=yes","PrivateDevices=yes","ProtectHome=yes","UMask=0077",
          "InaccessiblePaths=-/run/user -/run/dbus -/run/docker.sock -/run/systemd/private",
          "RuntimeMaxSec=1200","StandardOutput=null","StandardError=null")
    checked("/usr/bin/systemd-run","--quiet","--wait","--collect","--unit=stage-2835-data.service",
            "--setenv=HOME="+str(HOME),*("--property="+p for p in args),
            "/usr/bin/python3","-I","-B",str(WORKER),action,timeout=1260)


def identity_of(path):
    require(path.resolve(strict=True)==path and path.is_dir())
    info=path.stat()
    return info.st_dev,info.st_ino


def stop_writer(ctl):
    ctl("stop",LISTEN.name,PROXY.name)
    ctl("stop",DURABLE)
    for unit in (DURABLE,LISTEN.name,PROXY.name):
        require(ctl("show",unit,"-p","ActiveState","--value") in (b"inactive",b"failed"))
    require(ctl("show",DURABLE,"-p","MainPID","--value")==b"0")


def guard_paths(ctl,roster=False,pending=True):
    paths=[RESET,OVERRIDE,SIGNED,PREVIOUS_MASK,MASK]
    if pending:
        paths.append(HOLD)
    if roster:
        paths.append(HISTORY)
    require(ctl("show",DURABLE,"-p","DropInPaths","--value")==b" ".join(map(bytes,paths)))
    require(str(OTHER).encode() in ctl("show",DURABLE,"-p","InaccessiblePaths","--value").split()
            or ("-"+str(OTHER)).encode() in ctl("show",DURABLE,"-p","InaccessiblePaths","--value").split())


def finish_guard(ctl,roster):
    HOLD.unlink()
    ctl("daemon-reload")
    guard_paths(ctl,roster,False)
    PERMIT.unlink()


def recover_history(ctl,before,created):
    stop_writer(ctl)
    require(ctl("show","stage-2835-data.service","-p","ActiveState","--value") in (b"inactive",b"failed"))
    if identity_of(STATE)!=before:
        require(identity_of(OTHER)==before)
        worker("exchange")
    require(identity_of(STATE)==before)
    if HISTORY in created:
        HISTORY.unlink()
    ctl("daemon-reload")
    guard_paths(ctl,False,HOLD.exists())
    if HOLD.exists():
        finish_guard(ctl,False)
    ctl("reset-failed",DURABLE)
    ctl("start",DURABLE)
    isolated(ctl)
    ctl("start",LISTEN.name)
    probe_socket()


def readonly_evidence(ctl,data):
    import hashlib
    require(OLD_WORKER.resolve(strict=True)==OLD_WORKER and OLD_WORKER.stat().st_uid==0
            and not OLD_WORKER.stat().st_mode & 0o022)
    require(hashlib.sha256(OLD_WORKER.read_bytes()).hexdigest()==
            "14131f0e0eaf69f5338eb06a7cbec5fce9827205ad066fa93858d7421d486d53")
    require(identity_of(STATE)!=identity_of(PREVIOUS))
    require(ctl("show",DURABLE,"-p","ExecStart","--value").find(bytes(UPDATED))>=0)
    masked=ctl("show",DURABLE,"-p","InaccessiblePaths","--value").split()
    for path in (PREVIOUS,HOME/"retained-machine"):
        require(bytes(path) in masked or b"-"+bytes(path) in masked)
    require(ctl("is-active",LISTEN.name)==b"active")
    require(ctl("is-enabled",LISTEN.name)==b"enabled")
    require(ctl("is-active",PROXY.name)==b"active")
    # Both customer trees are read-only. Only private scratch is writable.
    args=("User="+USER,"PrivateNetwork=yes","PrivateTmp=yes","ProtectSystem=strict",
          "ReadOnlyPaths="+str(HOME),"NoNewPrivileges=yes","PrivateDevices=yes",
          "ProtectHome=yes","UMask=0077",
          "InaccessiblePaths=-/run/user -/run/dbus -/run/docker.sock -/run/systemd/private",
          "RuntimeMaxSec=450","StandardOutput=null","StandardError=null")
    checked("/usr/bin/systemd-run","--quiet","--wait","--collect",
            "--setenv=HOME="+str(HOME),*("--property="+p for p in args),
            "/usr/bin/python3","-I","-B","-c",data,"inspect",timeout=480)


def setup_history(script,members,client,fetch,data,inspect_only):
    require(os.geteuid()==0 and socket.gethostname()=="prod-gw-brtnrg-01")
    ctl=lambda *args: checked("systemctl",*args,timeout=2460).strip()
    preflight()
    pid=isolated(ctl)
    probe_socket()
    require(ctl("show",DURABLE,"-p","DropInPaths","--value")==b" ".join(map(bytes,(RESET,OVERRIDE,SIGNED,PREVIOUS_MASK))))
    prior=browser_script(script,members)
    marker='subprocess.Popen(CLI+["gateway","--port",PORT]'
    signed=prior.replace(marker,'subprocess.Popen([CLI[0],"--import","'+FETCH.as_uri()+'",*CLI[1:],"gateway","--port",PORT]')
    for path,expected in ((WEB,prior),(FRAGMENT,DEFINITION),(RESET,RESET_UNIT),
                          (OVERRIDE,OVERRIDE_UNIT),(LISTEN,SOCKET_UNIT),(PROXY,PROXY_UNIT),
                          (CLIENT,client),(FETCH,fetch),(UPDATED,signed),(SIGNED,SIGNED_DEF),
                          (IDENTITY,IDENTITY_DEF),(REQUEST,REQUEST_DEF),
                          (PREVIOUS_MASK,MASK_DEF.replace(str(OTHER),str(PREVIOUS)))):
        require(path.resolve(strict=True)==path and path.stat().st_uid==0
                and not path.stat().st_mode & 0o022 and path.read_text()==expected)
    for p in (WORKER,HISTORY,OTHER,MASK,HOLD,PERMIT):
        require(not os.path.lexists(p))
    require(ctl("is-active",IDENTITY.name)==b"active")
    require(ctl("show","stage-2835-data.service","-p","LoadState","--value")==b"not-found")
    before=identity_of(STATE)
    require(shutil.disk_usage(HOME).free>20*1024**3)
    roster=roster_script(signed,members)
    compile(roster,"<roster>","exec")
    compile(data,"<data>","exec")
    require(ROSTER.resolve(strict=True)==ROSTER and ROSTER.stat().st_uid==0
            and not ROSTER.stat().st_mode & 0o022 and ROSTER.read_text()==roster)
    readonly_evidence(ctl,data)
    require(isolated(ctl)==pid and identity_of(STATE)==before)
    print("Prior writer verified. Both trees retained. Column order differs. No runs.",flush=True)
    if inspect_only:
        return
    created=[]
    def write(path,value):
        with path.open("x") as stream:
            created.append(path)
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
            os.fchown(stream.fileno(),0,pwd.getpwnam(USER).pw_gid)
            os.fchmod(stream.fileno(),0o644 if path==HISTORY else 0o640)
    write(WORKER,data)
    # Keep both trees separated across rollback. A reboot loses the /run
    # permit and blocks automatic startup until the host owner reconciles.
    write(MASK,MASK_DEF)
    write(PERMIT,"pending")
    write(HOLD,HOLD_DEF)
    ctl("daemon-reload")
    guard_paths(ctl)
    require(isolated(ctl)==pid)
    # Defer cancellation through each atomic exchange and reconcile by inode.
    signal.signal(signal.SIGHUP,signal.SIG_IGN)
    try:
        stop_writer(ctl)
        worker("prepare")
        candidate=identity_of(OTHER)
        require(candidate!=before and identity_of(STATE)==before)
        worker("exchange")
        require(identity_of(STATE)==candidate and identity_of(OTHER)==before)
        write(HISTORY,HISTORY_DEF)
        checked("systemd-analyze","verify",str(FRAGMENT))
        ctl("daemon-reload")
        guard_paths(ctl,True)
        ctl("start",DURABLE)
        require(isolated(ctl)!=pid)
        worker("check")
        print("Session records, avatar and 14 paused schedules verified. No runs.",flush=True)
        require(select.select([sys.stdin.buffer],[],[],120)[0])
        require(sys.stdin.buffer.readline(32)==b"confirmed\n")
        ctl("start",LISTEN.name)
        probe_socket()
        finish_guard(ctl,True)
    except BaseException:
        try:
            recover_history(ctl,before,created)
        except BaseException:
            raise ValueError("manual history reconciliation required") from None
        raise
