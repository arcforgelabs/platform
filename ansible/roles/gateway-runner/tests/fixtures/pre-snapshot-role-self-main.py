# Trusted pre-snapshot owner main, unchanged except fixture name.
# Provenance: 5b1da843289e0dd03478d49579eac072cab4b2cd ansible/roles/gateway-runner/files/platform-role-self
# Loaded with the installed owner shared helpers; no activation hook exists here.
def pre_snapshot_main(argv: list[str]) -> int:
    if os.geteuid() != 0:
        raise SystemExit("run as root")
    mode = argv[0] if len(argv) == 2 and argv[0] in ("tools", "check") else None
    tools = mode is not None
    if len(argv) != 1 + tools or not REF.fullmatch(argv[-1]):
        raise SystemExit(__doc__.split("\n\n")[1])
    sha = argv[-1]
    try:
        if tools:
            # Own lock first: a waiting full role run's marker is checked there.
            host_lock(TOOLS_LOCK)
            host_lock(ROLE_LOCK, shared=True)
        else:
            host_lock(ROLE_LOCK)
        with open(TARGET) as f:
            target = f.read().strip()
        if not HOST.fullmatch(target):
            raise Refused(f"{TARGET} does not hold a host name")
        with open(CONFIG) as f:
            repo = json.load(f)["repo"]
        token_tool = load("platform_github_token", f"{LIBEXEC}/platform-github-token")
        plan_source = load("platform_plan_source", f"{LIBEXEC}/platform-plan-source")
        token = token_tool.installation_token({"contents": "read"})
        sha = resolve(token_tool.github, repo, token, sha)
        os.makedirs(WORK, mode=0o700, exist_ok=True)
        not_older(token_tool.github, repo, token, sha)
        dest = os.path.join(WORK, ("check-" if mode == "check" else "") + sha)
        shutil.rmtree(dest, ignore_errors=True)
        os.mkdir(dest, 0o755)
        with plan_source.tarball(repo, token, sha) as stream:
            base = repo.replace("/", "-")
            unpack(stream, dest, (f"{base}-{sha}", f"{base}-{sha[:7]}"))
    except Refused as reason:
        print(f"platform-role-self: refused: {reason}", file=sys.stderr)
        return 1
    except (ValueError, KeyError, OSError, tarfile.TarError) as error:
        print(f"platform-role-self: refused: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    env = {"PATH": PATH, "HOME": "/root", "LANG": "C.UTF-8", "ANSIBLE_NOCOLOR": "1"}
    if mode == "check":
        print(f"platform-role-self: reviewed code at {sha[:12]}, check of the role on {target}, locally", file=sys.stderr)
        return check_only(target, os.path.join(dest, "ansible"), env)
    try:
        record(sha)
    except OSError as error:
        print(f"platform-role-self: refused: the installed commit could not be written: {type(error).__name__}", file=sys.stderr)
        return 1
    print(f"platform-role-self: reviewed code at {sha[:12]}, role on {target}, locally", file=sys.stderr)
    if mode == "tools":
        return tools_only(target, os.path.join(dest, "ansible"), env)
    return subprocess.run(command(target), cwd=os.path.join(dest, "ansible"), env=env).returncode
