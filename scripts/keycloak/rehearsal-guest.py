#!/usr/bin/python3
"""Start the synthetic Keycloak workload on one journal-owned Linode."""

import hashlib
import json
import os
import socket
import subprocess
import sys
from pathlib import Path


ROOT = Path("/run/keycloak-rehearsal")
PINNED_KEYS = ("keycloak_image", "cloudflared_url", "cloudflared_sha256")
CA = "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem"
DATABASE = ("jdbc:postgresql://aws-ap-southeast-2-1.pg.psdb.cloud:5432/postgres"
            f"?sslmode=verify-full&sslrootcert={CA}&sslNegotiation=direct&connectTimeout=10")


def run(*args, env=None):
    subprocess.run(args, check=True, timeout=360, env=env, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)


def prepare(pins):
    if set(pins) != set(PINNED_KEYS):
        raise ValueError("invalid package pins")
    run("cloud-init", "status", "--wait")
    env = {**os.environ, "DEBIAN_FRONTEND": "noninteractive"}
    run("apt-get", "-qq", "update", env=env)
    run("apt-get", "-qq", "-o", "Dpkg::Lock::Timeout=90", "install", "--no-install-recommends",
        "-y", "docker.io", "caddy", env=env)
    run("systemctl", "disable", "--now", "caddy.service")
    package = ROOT / "cloudflared.deb"
    run("curl", "--fail", "--silent", "--show-error", "--proto", "=https", "--max-time", "90",
        "--output", str(package), pins["cloudflared_url"])
    with package.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != pins["cloudflared_sha256"]:
            raise ValueError("cloudflared package digest mismatch")
    run("apt-get", "-qq", "install", "-y", str(package), env=env)
    run("docker", "pull", pins["keycloak_image"])


def start(node, config):
    expected = {"image", "host", "schema", "db_user", "db_password", "tunnel_token", "realm"}
    if set(config) != expected or node not in ("a", "b"):
        raise ValueError("invalid rehearsal input")
    if config["schema"] != "keycloak_ha_rehearsal":
        raise ValueError("unexpected rehearsal schema")
    env = {
        "KC_DB": "postgres", "KC_DB_URL": f"{DATABASE}&currentSchema={config['schema']}", "KC_DB_SCHEMA": config["schema"],
        "KC_DB_USERNAME": config["db_user"], "KC_DB_PASSWORD": config["db_password"],
        "KC_DB_POOL_INITIAL_SIZE": "1", "KC_DB_POOL_MIN_SIZE": "1", "KC_DB_POOL_MAX_SIZE": "2",
        "KC_HOSTNAME": f"https://{config['host']}", "KC_HTTP_ENABLED": "true",
        "KC_PROXY_HEADERS": "xforwarded", "KC_FEATURES": "stateless",
        "KC_HEALTH_ENABLED": "true", "KC_METRICS_ENABLED": "true",
        "KC_CACHE": "ispn", "KC_CACHE_STACK": "jdbc-ping", "KC_CACHE_EMBEDDED_MTLS_ENABLED": "true",
        "KC_CACHE_EMBEDDED_CLUSTER_NAME": f"rehearsal-{node}", "KC_CACHE_EMBEDDED_NODE_NAME": f"node-{node}",
        "JAVA_OPTS_KC_HEAP": "-Xms128m -Xmx768m",
    }
    if any("\n" in value or "\r" in value for value in env.values()):
        raise ValueError("unexpected line break in environment")
    envfile = ROOT / "keycloak.env"
    envfile.write_text("".join(f"{key}={value}\n" for key, value in env.items()))

    args = ["docker", "run", "--detach", "--name", "rehearsal-keycloak", "--env-file", str(envfile),
            "--log-driver", "none", "-p", "127.0.0.1:8180:8080", "-p", "127.0.0.1:9000:9000"]
    if node == "a":
        realm = ROOT / "rehearsal-realm.json"
        realm.write_text(json.dumps(config["realm"]))
        realm.chmod(0o444)  # The private parent is 0700. The Keycloak UID reads the file bind mount.
        args += ["--mount", f"type=bind,source={realm},target=/opt/keycloak/data/import/rehearsal-realm.json,readonly"]
    try:
        run(*args, config["image"], "start", *(["--import-realm"] if node == "a" else []))
    finally:
        envfile.unlink(missing_ok=True)

    caddy = ROOT / "Caddyfile"
    caddy.write_text(f"""{{
  admin off
  auto_https off
}}
http://:8080 {{
  bind 127.0.0.1
  reverse_proxy 127.0.0.1:8180 {{
    header_up X-Forwarded-Proto https
    header_up X-Forwarded-Host {config['host']}
    header_down X-Rehearsal-Node {node}
  }}
}}
""")
    (ROOT / "tunnel.token").write_text(config["tunnel_token"])
    run("systemd-run", "--quiet", "--unit=keycloak-rehearsal-origin", "/usr/bin/caddy", "run",
        "--adapter", "caddyfile", "--config", str(caddy))


def main():
    os.umask(0o077)
    action, node = sys.argv[1:]
    if node not in ("a", "b") or socket.gethostname() != f"keycloak-ha-rehearsal-{node}":
        raise ValueError("unexpected rehearsal host")
    if action == "prepare":
        prepare(json.load(sys.stdin))
    elif action == "start":
        start(node, json.load(sys.stdin))
    elif action == "connect":
        run("systemd-run", "--quiet", "--unit=keycloak-rehearsal-tunnel", "/usr/bin/cloudflared",
            "tunnel", "--no-autoupdate", "--metrics", "127.0.0.1:20241", "run",
            "--token-file", str(ROOT / "tunnel.token"))
    elif action == "connected":
        run("curl", "--fail", "--silent", "--max-time", "3", "http://127.0.0.1:20241/ready")
    elif action == "ready":
        run("curl", "--fail", "--silent", "--max-time", "3", "http://127.0.0.1:9000/health/ready")
    else:
        raise ValueError("unknown rehearsal action")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"rehearsal guest step failed ({type(error).__name__})", file=sys.stderr)
        sys.exit(1)
