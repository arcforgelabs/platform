"""Read-only qualification for the customer role. Never enroll an existing home."""


def fresh_customer():
    import grp
    try:
        pwd.getpwnam("openclaw")
    except KeyError:
        pass
    else:
        return False
    try:
        grp.getgrnam("openclaw")
    except KeyError:
        pass
    else:
        return False
    return not any(os.path.lexists(p) for p in (
        "/home/openclaw", "/etc/arcforge-isolated-v1",
        "/etc/systemd/system/openclaw-gateway.service"))


def standard_check(data, *, reconcile=False):
    require(os.geteuid() == 0 and socket.gethostname() == "prod-gw-brtnrg-01")
    ctl = lambda *args: checked("systemctl", *args, timeout=60).strip()
    preflight()
    pid = isolated(ctl)
    probe_socket()
    guard_paths(ctl, True, False)
    require(bytes(ROSTER) in ctl("show", DURABLE, "-p", "ExecStart", "--value"))
    for path, expected in ((FRAGMENT, DEFINITION), (MASK, MASK_DEF), (HISTORY, HISTORY_DEF),
                           (PREVIOUS_MASK, MASK_DEF.replace(str(OTHER), str(PREVIOUS)))):
        require(path.resolve(strict=True) == path and path.stat().st_uid == 0
                and not path.stat().st_mode & 0o022 and path.read_text() == expected)
    require(not any(os.path.lexists(p) for p in (PERMIT, HOLD)))
    require(len({identity_of(p) for p in (STATE, PREVIOUS, OTHER)}) == 3)
    require(ctl("show", DURABLE, "-p", "NoNewPrivileges", "--value") == b"yes")
    require(ctl("show", DURABLE, "-p", "ProtectSystem", "--value") == b"strict")
    require(ctl("is-active", IDENTITY.name) == b"active")
    print("Isolated writer and retained trees verified.", flush=True)
    args = ("User=" + USER, "PrivateNetwork=yes", "PrivateTmp=yes", "ProtectSystem=strict",
            "ReadOnlyPaths=" + str(HOME), "NoNewPrivileges=yes", "PrivateDevices=yes",
            "ProtectHome=yes", "UMask=0077", "RuntimeMaxSec=450",
            "InaccessiblePaths=-/run/user -/run/dbus -/run/docker.sock -/run/systemd/private",
            "StandardOutput=null", "StandardError=null")
    checked("/usr/bin/systemd-run", "--quiet", "--wait", "--collect", "--setenv=HOME=" + str(HOME),
            *("--property=" + p for p in args), "/usr/bin/python3", "-I", "-B", "-c", data,
            "standard-check", timeout=480)
    require(isolated(ctl) == pid)
    print("History and 14 paused jobs verified. No runs.", flush=True)
    if reconcile:
        return runtime_check(ctl, pid)
    require(fresh_customer())
    print("Fresh customer account and home eligible.", flush=True)
    require(Path("/sys/fs/cgroup/cgroup.controllers").is_file())
    require(int(Path("/proc/sys/user/max_user_namespaces").read_text()) > 0)
    require(shutil.disk_usage("/home").free > 32 * 1024**3)
    require(os.stat("/home").st_dev == os.stat(HOME).st_dev)
    print("Rootless prerequisites and space checked. No install.", flush=True)
