"""Install personal Sure or upgrade the known personal bank filter only."""
import os
import hashlib
from pathlib import Path
import secrets
import socket
from string import Template
import subprocess
import tempfile
import time


def run(*args):
    return subprocess.run(args, check=True, stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, timeout=620).stdout.strip()


def healthy(port):
    try:
        return run("/usr/bin/curl", "-sS", "-m", "2", "-o", "/dev/null", "-w", "%{http_code}",
                   "-H", "X-Forwarded-Proto: https", f"http://127.0.0.1:{port}/up") == "200"
    except subprocess.CalledProcessError:
        return False


def env_digest(files):
    return hashlib.sha256(b"\x00".join(files[name].encode() for name in
                                      ("sure.env", "postgres.env", "redis.env"))).hexdigest()


def upgrade_filter(project, unit, contents, replacement):
    path = project / "redbark_boundary.rb"
    current = path.read_bytes()
    pending = project / ".redbark-update"
    previous = pending.read_bytes() if pending.exists() else current
    if (pending.is_symlink() or path.is_symlink() or unit.is_symlink() or unit.read_text() != contents or
            current not in (previous, replacement.encode()) or hashlib.sha256(previous).hexdigest() !=
             "267928d012e362c30f4a90db916d17088708e547e90d512222fc02c7a56e7981"):
        raise RuntimeError()
    run("/usr/bin/systemctl", "is-active", "--quiet", unit.name)
    if not pending.exists() and not healthy(3001):
        raise RuntimeError()

    def deploy(data):
        with tempfile.NamedTemporaryFile(dir=project, delete=False) as stage:
            stage.write(data)
            stage.flush()
            os.fsync(stage.fileno())
        os.chmod(stage.name, 0o644)
        os.replace(stage.name, path)
        compose = ("/usr/bin/docker", "compose", "-f", str(project / "compose.yaml"))
        run(*compose, "up", "-d", "--no-deps", "--force-recreate", "web", "worker")
        for _ in range(40):
            if healthy(3001) and healthy(3000) and set(run(
                    *compose, "ps", "--status", "running", "--services").splitlines()) >= {"web", "worker"}:
                return
            time.sleep(2)
        raise RuntimeError()

    if not pending.exists():
        os.link(path, pending)
    try:
        deploy(replacement.encode())
    except Exception:
        deploy(previous)
        pending.unlink()
        raise
    pending.unlink()


def install(files, auth):
    os.umask(0o077)
    project = Path("/etc/sure-personal")
    service = "sure-personal.service"
    unit = Path("/etc/systemd/system") / service
    if os.geteuid() or socket.gethostname() != "sure-1" or not healthy(3000):
        raise RuntimeError()
    for file, required in {
        "sure.env": ["SURE_OWNER_EMAIL=" + auth["owner_email"], "OIDC_CLIENT_ID=sure-finance"],
        "oidc.env": ["SURE_OWNER_SUBJECT=" + auth["owner_subject"]],
    }.items():
        if not set(required).issubset((Path("/etc/sure") / file).read_text().splitlines()):
            raise RuntimeError()
    mem = int(Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0])
    disk = os.statvfs("/var/lib/docker")
    if disk.f_bavail * disk.f_frsize < 10 * 1024**3:
        raise RuntimeError()
    contents = files.pop(service)
    oidc = ("OIDC_CLIENT_SECRET=" + auth["client_secret"] +
            "\nSURE_OWNER_SUBJECT=" + auth["owner_subject"] + "\n")
    if os.path.lexists(project):
        if project.is_symlink() or project.stat().st_uid or project.stat().st_mode & 0o077:
            raise RuntimeError()
        for name, expected in files.items():
            if name not in ("sure.env.tftpl", "redbark_boundary.rb") and (project / name).read_text() != expected:
                raise RuntimeError()
        if (project / "oidc.env").read_text() != oidc:
            raise RuntimeError()
        existing = {name: (project / name).read_text() for name in ("sure.env", "postgres.env", "redis.env")}
        if (project / "environment.sha256").read_text() != env_digest(existing):
            raise RuntimeError()
        if (project / "template.sha256").read_text() != hashlib.sha256(files["sure.env.tftpl"].encode()).hexdigest():
            raise RuntimeError()
        boundary = project / "redbark_boundary.rb"
        if boundary.is_symlink():
            raise RuntimeError()
        if (project / ".redbark-update").exists() or boundary.read_bytes() != files[boundary.name].encode():
            return upgrade_filter(project, unit, contents, files[boundary.name])
        if healthy(3001) and not unit.is_symlink() and unit.read_text() == contents:
            return
        if mem < 1600 * 1024:
            raise RuntimeError()
        return start(project, unit, contents)
    if mem < 1600 * 1024 or os.path.lexists(unit):
        raise RuntimeError()
    for args in [("ps", "-aq"), ("volume", "ls", "-q"), ("network", "ls", "-q")]:
        if run("/usr/bin/docker", *args, "--filter", "label=com.docker.compose.project=sure-personal"):
            raise RuntimeError()
    if any(v.startswith("sure-personal_") for v in run("/usr/bin/docker", "volume", "ls", "-q").splitlines()):
        raise RuntimeError()
    with socket.socket() as check:
        check.bind(("127.0.0.1", 3001))
    pg, redis = secrets.token_hex(32), secrets.token_hex(32)
    files["template.sha256"] = hashlib.sha256(files["sure.env.tftpl"].encode()).hexdigest()
    files["sure.env"] = Template(files.pop("sure.env.tftpl")).substitute(
        secret_key_base=secrets.token_hex(64), postgres_password=pg,
        redis_password=redis, owner_email=auth["owner_email"])
    files["postgres.env"] = "POSTGRES_DB=sure_production\nPOSTGRES_USER=sure_user\nPOSTGRES_PASSWORD=" + pg + "\n"
    files["redis.env"] = "REDIS_PASSWORD=" + redis + "\n"
    files["oidc.env"] = oidc
    files["environment.sha256"] = env_digest(files)
    with tempfile.TemporaryDirectory(dir="/etc") as tmp:
        stage = Path(tmp)
        for name, text in files.items():
            path = stage / name
            path.write_text(text)
            if name.endswith(".rb"):
                path.chmod(0o644)
        preview = stage / "preview.yaml"
        preview.write_text(files["compose.yaml"].replace(str(project) + "/", str(stage) + "/"))
        run("/usr/bin/docker", "compose", "-f", str(preview), "config", "--quiet")
        preview.unlink()
        stage.rename(project)
    start(project, unit, contents)


def start(project, unit, contents):
    service = unit.name
    if os.path.lexists(unit):
        if unit.is_symlink() or unit.read_text() != contents:
            raise RuntimeError()
    else:
        with unit.open("x") as output:
            output.write(contents)
        unit.chmod(0o644)
    systemctl = "/usr/bin/systemctl"
    run(systemctl, "daemon-reload")
    try:
        run(systemctl, "start", service)
        for _ in range(25):
            if healthy(3001) and healthy(3000):
                run(systemctl, "enable", service)
                return
            time.sleep(2)
        raise RuntimeError()
    except Exception:
        subprocess.run([systemctl, "stop", service], check=False)
        run("/usr/bin/docker", "compose", "-f", str(project / "compose.yaml"), "stop")
        raise
