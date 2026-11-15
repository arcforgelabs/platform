#!/usr/bin/python3 -I
"""Fetch the pinned sign-in theme JAR from the platform release. Root only.

    fetch-theme.py <role defaults/main.yml> <dest>

The Accounts Theme Release workflow puts the JAR on a release
accounts-theme-v<version> of the private platform repo, so the Keycloak box
cannot download it. The gateway fetches it here with a short-lived
contents=read App token (platform-github-token), checks the SHA-256 against
the role's pin and writes it root-only to <dest>; the keycloak role copies it
to the box. With no keycloak_theme_version it writes nothing: the pin is
still the public console release, which the box downloads. The token goes only to api.github.com: the asset API answers with
a redirect to GitHub's release-asset host, which is followed without it.
"""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
ASSET_HOSTS = {"objects.githubusercontent.com", "release-assets.githubusercontent.com"}
MAX_BYTES = 20 * 1024 * 1024
UA = "arcforge-platform-runner"
VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
REPO_RE = re.compile(r"^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$")
TOKEN_TOOL = os.environ.get("PLATFORM_GITHUB_TOKEN_TOOL", "/usr/local/libexec/platform-runner/platform-github-token")


class Refused(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def pin(defaults: dict) -> tuple[str, str, str, str]:
    """(repo, tag, asset name, sha256) from the role defaults, checked."""
    repo = str(defaults.get("keycloak_theme_repo", ""))
    version = str(defaults.get("keycloak_theme_version", ""))
    sha = str(defaults.get("keycloak_theme_sha256", ""))
    if not REPO_RE.match(repo):
        raise Refused(f"keycloak_theme_repo {repo!r} is not owner/name")
    if not VERSION_RE.match(version):
        raise Refused(f"keycloak_theme_version {version!r} is not X.Y.Z")
    if not SHA_RE.match(sha):
        raise Refused("keycloak_theme_sha256 is not set: pin the SHA-256 from the release's .sha256 file")
    return repo, f"accounts-theme-v{version}", f"arcforge-keycloak-theme-{version}.jar", sha


def api(opener, url: str, token: str, accept: str = "application/vnd.github+json"):
    return opener.open(urllib.request.Request(url, headers={
        "Accept": accept, "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": UA,
    }), timeout=30)


def fetch(opener, repo: str, tag: str, name: str, sha: str, token: str) -> bytes:
    with api(opener, f"{API}/repos/{repo}/releases/tags/{tag}", token) as response:
        release = json.load(response)
    assets = [a for a in release.get("assets", []) if a.get("name") == name]
    if len(assets) != 1:
        raise Refused(f"release {tag} has no single asset {name}")
    url = f"{API}/repos/{repo}/releases/assets/{int(assets[0]['id'])}"
    try:
        api(opener, url, token, accept="application/octet-stream").close()
        raise Refused("the asset API did not redirect")
    except urllib.error.HTTPError as error:
        if error.code not in (301, 302, 307):
            raise
        location = error.headers.get("Location", "")
    parts = urllib.parse.urlsplit(location)
    if parts.scheme != "https" or parts.hostname not in ASSET_HOSTS:
        raise Refused(f"the asset redirects to {parts.hostname!r}, not a GitHub release-asset host")
    # The redirect URL carries its own short signature; the App token stays here.
    with opener.open(urllib.request.Request(location, headers={"User-Agent": UA}), timeout=120) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise Refused(f"{name} is larger than {MAX_BYTES} bytes")
    got = hashlib.sha256(data).hexdigest()
    if got != sha:
        raise Refused(f"{name} has SHA-256 {got}, not the pinned {sha}")
    return data


def load_token_tool():
    loader = importlib.machinery.SourceFileLoader("platform_github_token", TOKEN_TOOL)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    if os.geteuid() != 0:
        raise SystemExit("run as root")
    import yaml  # Ansible's dependency, on the gateway with it.

    with open(sys.argv[1]) as f:
        defaults = yaml.safe_load(f)
    if not defaults.get("keycloak_theme_version"):
        print("theme: pinned to the public console release; the box downloads it", file=sys.stderr)
        return
    repo, tag, name, sha = pin(defaults)
    try:
        token = load_token_tool().installation_token({"contents": "read"}, repo.split("/", 1)[1])
        data = fetch(urllib.request.build_opener(NoRedirect), repo, tag, name, sha, token)
    except Refused as error:
        raise SystemExit(f"theme not fetched: {error}")
    fd = os.open(sys.argv[2], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    print(f"theme {tag}: {name} fetched, SHA-256 matches the pin", file=sys.stderr)


if __name__ == "__main__":
    main()
