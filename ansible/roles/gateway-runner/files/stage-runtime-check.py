"""Fixed metadata only. Do not start the engine, enter a desktop or read its home."""


def runtime_check(ctl, pid):
    import grp
    import stat

    def probe(*args):
        result = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=15)
        return result.stdout.strip() if not result.returncode else None

    def present(path):
        return os.path.lexists(path)

    def masked(unit):
        return (ctl("show", unit, "-p", "LoadState", "--value") == b"masked"
                and ctl("show", unit, "-p", "ActiveState", "--value") == b"inactive")

    def installed(pkg):
        return probe("/usr/bin/dpkg-query", "-W", "-f=${Status}", pkg) == b"install ok installed"

    def owned(path, uid, kind):
        if not present(path):
            return False
        item = os.lstat(path)
        return item.st_uid == uid and kind(item.st_mode) and not item.st_mode & 0o022

    try:
        user = pwd.getpwnam("openclaw")
    except KeyError:
        user = None
    try:
        group = grp.getgrnam("openclaw")
    except KeyError:
        group = None
    home = "/home/openclaw"
    account = bool(user and group and user.pw_uid >= 1000 and user.pw_dir == home
                   and user.pw_gid == group.gr_gid and group.gr_gid > 0
                   and set(os.getgrouplist("openclaw", user.pw_gid)) == {user.pw_gid})
    flags = [masked("docker.socket"), masked("docker.service"), not present("/run/docker.sock"),
             installed("docker.io"), installed("docker-buildx"), installed("rootlesskit"),
             user is not None, group is not None, present(home), account,
             bool(account and owned(home, user.pw_uid, stat.S_ISDIR)),
             present("/etc/arcforge-isolated-v1"), owned("/etc/arcforge-isolated-v1", 0, stat.S_ISREG),
             not present("/etc/systemd/system/openclaw-gateway.service")]
    # Observe only kernel records. Never connect to an engine or desktop socket.
    daemon = loopback = other = False
    if account:
        active = Path("/sys/fs/cgroup/user.slice") / f"user-{user.pw_uid}.slice" / f"user@{user.pw_uid}.service"
        for scope in ("app.slice", "background.slice", ""):
            group_dir = active / scope / "arc-sandbox.service"
            if not group_dir.is_dir():
                continue
            for tasks in group_dir.rglob("cgroup.procs"):
                for raw in tasks.read_text().splitlines():
                    if not raw.isdecimal():
                        continue
                    proc = Path("/proc") / raw
                    try:
                        if (proc.stat().st_uid == user.pw_uid and (proc/"comm").read_text().strip() == "dockerd"
                                and (proc/"exe").samefile("/usr/bin/dockerd")):
                            daemon = True
                    except (FileNotFoundError, ProcessLookupError, PermissionError):
                        continue
    for table in (Path("/proc/net/tcp"), Path("/proc/net/tcp6")):
        if not table.exists():
            continue
        for line in table.read_text().splitlines()[1:]:
            fields = line.split()
            if fields[3] == "0A" and fields[1].endswith(":170C"):
                if fields[1] == "0100007F:170C" and account and int(fields[7]) == user.pw_uid:
                    loopback = True
                else:
                    other = True
    flags.extend([daemon, loopback, other])
    require(isolated(ctl) == pid)
    probe_socket()
    print("runtime=" + "".join("1" if flag else "0" for flag in flags), flush=True)
