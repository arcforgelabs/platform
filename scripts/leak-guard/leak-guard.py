#!/usr/bin/env python3
"""Leak guard: find real names, addresses and secret shapes in outbound text.

Platform#1306 step 6. One checker with two callers:

- 6a, the trusted pre-publication check (.github/workflows/prepublish-check.yml):
  it reads commits, pull request text, comments, the tree and built bundles
  before they go out. A public check cannot take back a public push.
- 6b, the public CI guard (.github/workflows/leak-guard.yml): it reads the
  pull request as data through the GitHub API. It never runs pull request
  code, and pull request code never gets the key.

Names are found by keyed hash, with the one deny list of the public route:
scripts/public-guard/denylist.py, its digest file deny-hashes.txt and its
key PLATFORM_DENY_KEY (step 5 owns them). The digests are HMAC-SHA256 of
folded name forms; the list never holds a name. A reader without the key cannot test a guessed name
offline, and the public guard limits how often a person can ask it
(rate-limit). A finding never prints the matched text: only its kind, rule
and place.

Standard library only (Python 3.11 or later), so the trusted caller can run
it from a sparse checkout with no install step.

    leak-guard.py scan     [--names] [--public-runners]
                           [--tree DIR] [--diff FILE] [--metadata FILE]
                           [--git DIR --range A..B] [--artifact PATH ...]
    leak-guard.py github-guard --repo R --pr N --actor A --workflow F --limit N ...
    leak-guard.py fetch-pr-text --repo R --pr N --out FILE
    leak-guard.py pr-scan  --pr-json F --files-json F --commits-json F ...
    leak-guard.py rate-limit --runs-json F --limit N [--trusted]

Exit codes: 0 clean, 1 findings, 2 refused (bad input, missing key, over the
rate limit). Every refusal fails closed.
"""
from __future__ import annotations

import argparse
import dataclasses
import gzip
import importlib.util
import io
import ipaddress
import json
import os
import re
import subprocess
import sys
import tarfile
import tomllib
import unicodedata
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
RULES_FILE = HERE / "rules.toml"

# The one deny list of the public route (step 5 owns it): its module, its
# key (PLATFORM_DENY_KEY) and its digest file. The guards never keep a list
# of their own.
PUBLIC_GUARD = HERE.parent / "public-guard" / "denylist.py"
# Bounds, so one large input cannot make a run take hours.
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 5000
MAX_ARCHIVE_DEPTH = 3


class Refusal(Exception):
    """The check cannot give a true answer. The caller fails closed."""


# --------------------------------------------------------------------------
# Rules

# Secret shapes: public patterns. Each id names one kind of credential.
# Keep each one narrow: a broad pattern teaches people to ignore the guard.
SECRET_SHAPES: list[tuple[str, re.Pattern[str]]] = [
    ("private-key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----")),
    ("aws-access-key-id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("github-fine-grained-token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{60,}\b")),
    ("stripe-secret-key", re.compile(r"\b[sr]k_(?:live|test)_[A-Za-z0-9]{20,}\b")),
    ("slack-token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    ("slack-webhook", re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/]{20,}")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("anthropic-key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("openai-key", re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{40,}")),
    ("age-secret-key", re.compile(r"\bAGE-SECRET-KEY-1[0-9A-Z]{58}\b")),
    ("tailscale-key", re.compile(r"\btskey-[a-z]+-[A-Za-z0-9]{6,}-[A-Za-z0-9]{10,}")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{16,}")),
    ("url-password", re.compile(r"\b[a-z][a-z0-9+.-]{1,15}://[^\s/:@'\"]{1,64}:([^\s/@'\"]{6,128})@[A-Za-z0-9.-]+")),
]
# url-password: a value that only names where the password comes from.
PLACEHOLDER = re.compile(r"^(?:\$|\{|<|\*|%|x+$|X+$|\.\.\.|password$|pass$|secret$|token$|changeme$)", re.I)

IPV4 = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w]|\.\d)")
IPV6 = re.compile(r"(?<![\w:.])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:])")
EMAIL = re.compile(r"(?<![\w.%+-])[A-Za-z0-9._%+-]{1,64}@([A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})*\.([A-Za-z]{2,24}))\b")
# A "domain" that ends in one of these is a file name (icon@2x.png).
FILE_TLDS = {
    "png", "jpg", "jpeg", "gif", "svg", "webp", "ico", "js", "mjs", "cjs", "ts", "tsx",
    "jsx", "json", "css", "map", "md", "html", "txt", "yml", "yaml", "toml", "py", "sh",
    "tf", "hcl", "lock", "woff", "woff2", "ttf", "zip", "gz", "tgz", "wasm", "pdf",
}

WORKFLOW_PATH = re.compile(r"(?:^|/)\.github/workflows/[^/]+\.ya?ml$")
RUNS_ON = re.compile(r"^(\s*)runs-on:\s*(.*?)\s*(?:#.*)?$")
REMOTE_REUSABLE = re.compile(r"^\s*(?:-\s*)?uses:\s*['\"]?[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/\.github/workflows/")
WORD = re.compile(r"[^\W_]+")
GLOBAL_UNICAST_V6 = ipaddress.IPv6Network((0x2000 << 112, 3))  # global unicast, the /3 from 2000


@dataclasses.dataclass(frozen=True)
class Rules:
    allowed_ipv4: frozenset[str]
    allowed_email_domains: tuple[str, ...]
    allowed_emails: frozenset[str]
    hosted_runner_labels: frozenset[str]
    hosted_runner_prefixes: tuple[str, ...]
    allowed_reusable: tuple[str, ...]


def load_rules(path: Path = RULES_FILE) -> Rules:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    for entry in data.get("ipv4", []):
        ip = ipaddress.ip_address(entry["address"])  # refuses a bad entry
        if not entry.get("reason"):
            raise Refusal(f"{path.name}: ipv4 {ip} has no reason")
    for entry in data.get("email", []):
        if not entry.get("reason"):
            raise Refusal(f"{path.name}: email entry has no reason")
    return Rules(
        allowed_ipv4=frozenset(e["address"] for e in data.get("ipv4", [])),
        allowed_email_domains=tuple(d.lower() for d in data["email_domains"]["allow"]),
        allowed_emails=frozenset(e["address"].lower() for e in data.get("email", [])),
        hosted_runner_labels=frozenset(data["runners"]["hosted"]),
        hosted_runner_prefixes=tuple(data["runners"]["hosted_prefixes"]),
        allowed_reusable=tuple(data["runners"].get("allowed_reusable", [])),
    )


# --------------------------------------------------------------------------
# Keyed name hashes: an adapter over scripts/public-guard/denylist.py


def load_denylist_module(path: Path = PUBLIC_GUARD):
    if not path.is_file():
        raise Refusal(f"no deny-list module at {path}")
    spec = importlib.util.spec_from_file_location("platform_denylist", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["platform_denylist"] = module
    spec.loader.exec_module(module)
    return module


def strip_accents(text: str) -> str:
    """So "Zéphyrine" folds like "Zephyrine" before the deny-list fold."""
    folded = unicodedata.normalize("NFKD", text)
    return "".join(c for c in folded if not unicodedata.combining(c))


class Names:
    """The public-guard Matcher. Counts one match per line it is given."""

    def __init__(self, matcher):
        self.matcher = matcher

    @classmethod
    def ready(cls, list_path: Path | None = None, environ=os.environ) -> "Names":
        module = load_denylist_module()
        try:
            matcher = module.Matcher.ready(list_path or module.LIST, environ)
        except module.NotReady as error:
            raise Refusal(f"the name check cannot run: {error}") from error
        return cls(matcher)

    def matches(self, text: str) -> int:
        return 1 if self.matcher.hit(strip_accents(text)) else 0


def is_archive(data: bytes) -> bool:
    return data[:4] == b"PK\x03\x04" or data[:2] == b"\x1f\x8b" or (len(data) > 262 and data[257:262] == b"ustar")


# --------------------------------------------------------------------------
# Findings


@dataclasses.dataclass(frozen=True, order=True)
class Finding:
    where: str  # file, "commit <sha> message", "pull request title", ...
    line: int  # 0 when the place has no line
    kind: str  # name | address | secret | runner | unchecked
    rule: str

    def show(self, hide_name_place: bool) -> str:
        if self.kind == "name" and hide_name_place:
            return f"{self.kind}/{self.rule}"
        place = f"{self.where}:{self.line}" if self.line else self.where
        return f"{place}: {self.kind}/{self.rule}"


class Scanner:
    def __init__(self, rules: Rules, deny: Names | None, public_runners: bool = False):
        self.rules = rules
        self.deny = deny
        self.public_runners = public_runners
        self.findings: list[Finding] = []

    # One line of text. Never stores or returns the matched text.
    def line(self, where: str, number: int, text: str) -> None:
        add = lambda kind, rule: self.findings.append(Finding(where, number, kind, rule))
        for rule, pattern in SECRET_SHAPES:
            for m in pattern.finditer(text):
                if rule == "url-password" and PLACEHOLDER.match(m.group(1)):
                    continue
                add("secret", rule)
        for m in IPV4.finditer(text):
            if self._public_ipv4(m.group(0)):
                add("address", "public-ipv4")
        for m in IPV6.finditer(text):
            if self._public_ipv6(m.group(0)):
                add("address", "public-ipv6")
        for m in EMAIL.finditer(text):
            if not self._allowed_email(m.group(0), m.group(1), m.group(2)):
                add("address", "email")
        if self.deny is not None:
            for _ in range(self.deny.matches(text)):
                add("name", "deny-list")

    def text(self, where: str, text: str, first_line: int = 1, whole_file: bool = False) -> None:
        lines = text.splitlines()
        for offset, line in enumerate(lines):
            self.line(where, first_line + offset if first_line else 0, line)
        # The runner rule reads a whole workflow file, never a piece of a
        # diff: a block-form runs-on needs its following lines.
        if whole_file and self.is_workflow(where):
            self.workflow(where, lines, first_line)

    def is_workflow(self, where: str) -> bool:
        return self.public_runners and bool(WORKFLOW_PATH.search(where))

    def name(self, where: str, name: str) -> None:
        """A published path or member name is text too (#1383 review P1)."""
        self.line(f"{where} (name)", 0, name)

    def workflow(self, where: str, lines: list[str], first_line: int = 1) -> None:
        """Public tree rule (#1306 step 8): jobs run on GitHub-hosted runners only."""
        for i, line in enumerate(lines):
            number = first_line + i if first_line else 0
            if REMOTE_REUSABLE.match(line) and not any(
                line.split("uses:", 1)[1].strip().strip("'\"").startswith(p)
                for p in self.rules.allowed_reusable
            ):
                self.findings.append(Finding(where, number, "runner", "remote-reusable-workflow"))
            m = RUNS_ON.match(line)
            if not m:
                continue
            value = m.group(2).strip("'\"")
            labels: list[str] = []
            if value.startswith("[") and value.endswith("]"):
                labels = [v.strip().strip("'\"") for v in value[1:-1].split(",") if v.strip()]
            elif value:
                labels = [value]
            else:  # block form: list items or a group/labels mapping below
                indent = len(m.group(1))
                for nxt in lines[i + 1 :]:
                    if nxt.strip() and len(nxt) - len(nxt.lstrip()) <= indent:
                        break
                    item = nxt.strip()
                    if item.startswith("- "):
                        labels.append(item[2:].strip().strip("'\""))
                    elif item:
                        labels.append(item)  # group: or labels: is never hosted
            if not labels or not all(self._hosted(l) for l in labels):
                self.findings.append(Finding(where, number, "runner", "not-github-hosted"))

    def _hosted(self, label: str) -> bool:
        if "${{" in label:
            return False  # an expression can pick a self-hosted label
        return label in self.rules.hosted_runner_labels or label.startswith(
            self.rules.hosted_runner_prefixes
        )

    def _public_ipv4(self, value: str) -> bool:
        parts = value.split(".")
        if any(len(p) > 1 and p.startswith("0") for p in parts):
            return False  # a version string, not an address
        try:
            ip = ipaddress.IPv4Address(value)
        except ValueError:
            return False
        return ip.is_global and not ip.is_multicast and value not in self.rules.allowed_ipv4

    def _public_ipv6(self, value: str) -> bool:
        if value.count(":") < 2 or not re.search(r"[0-9A-Fa-f]", value):
            return False
        try:
            ip = ipaddress.IPv6Address(value)
        except ValueError:
            return False
        # Global unicast only. Python calls "a::b" global, and
        # code is full of such pairs.
        return ip in GLOBAL_UNICAST_V6 and ip.is_global

    def _allowed_email(self, address: str, domain: str, tld: str) -> bool:
        if tld.lower() in FILE_TLDS:
            return True
        domain = domain.lower()
        if address.lower() in self.rules.allowed_emails:
            return True
        return any(domain == d or domain.endswith("." + d) for d in self.rules.allowed_email_domains)

    # ---- inputs

    def blob(self, where: str, data: bytes, depth: int = 0) -> None:
        """A file or archive member. Archives are opened; binary gives its strings."""
        if len(data) > MAX_FILE_BYTES:
            self.findings.append(Finding(where, 0, "unchecked", "too-large"))
            return
        if depth >= MAX_ARCHIVE_DEPTH and is_archive(data):
            # Past the depth limit the guard cannot see inside: not a pass.
            self.findings.append(Finding(where, 0, "unchecked", "archive-too-deep"))
            return
        if self._archive(where, data, depth):
            return
        if b"\0" in data[:8192]:
            # Binary: scan its printable strings, as `strings` would.
            for m in re.finditer(rb"[\x20-\x7e]{8,}", data):
                self.line(where, 0, m.group(0).decode("ascii"))
            return
        self.text(where, data.decode("utf-8", errors="replace"), whole_file=True)

    def _archive(self, where: str, data: bytes, depth: int) -> bool:
        if data[:4] == b"PK\x03\x04":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                infos = [i for i in z.infolist() if not i.is_dir()]
                self._member_count(where, len(infos))
                for info in infos:
                    self.name(f"{where}!{info.filename}", info.filename)
                    if info.file_size > MAX_FILE_BYTES:
                        self.findings.append(Finding(f"{where}!{info.filename}", 0, "unchecked", "too-large"))
                        continue
                    self.blob(f"{where}!{info.filename}", z.read(info), depth + 1)
            return True
        if data[:2] == b"\x1f\x8b":
            try:
                inner = gzip.GzipFile(fileobj=io.BytesIO(data)).read(MAX_FILE_BYTES + 1)
            except (OSError, EOFError):
                self.findings.append(Finding(where, 0, "unchecked", "bad-archive"))
                return True
            self.blob(f"{where}!gunzip", inner, depth + 1)
            return True
        if len(data) > 262 and data[257:262] == b"ustar":
            with tarfile.open(fileobj=io.BytesIO(data)) as t:
                members = [m for m in t.getmembers() if m.isfile()]
                self._member_count(where, len(members))
                for m in members:
                    self.name(f"{where}!{m.name}", m.name)
                    f = t.extractfile(m)
                    if f is not None:
                        self.blob(f"{where}!{m.name}", f.read(MAX_FILE_BYTES + 1), depth + 1)
            return True
        return False

    def _member_count(self, where: str, count: int) -> None:
        if count > MAX_ARCHIVE_MEMBERS:
            raise Refusal(f"{where}: more than {MAX_ARCHIVE_MEMBERS} archive members")

    def path(self, path: Path, label: str | None = None) -> None:
        label = label or str(path)
        if path.is_dir():
            for child in sorted(path.rglob("*")):
                relative = child.relative_to(path)
                if ".git" in relative.parts:
                    continue
                if child.is_file() or child.is_dir():
                    self.name(f"{label}/{relative}", str(relative))  # all parts: a name can span folders
                if child.is_file():
                    self.blob(f"{label}/{relative}", child.read_bytes())
        elif path.is_file():
            self.name(label, path.name)
            self.blob(label, path.read_bytes())

    def unified_diff(self, where_default: str, diff: str) -> None:
        """Only added lines count: a removed line is not published again.

        A file header ("+++ b/x") is read only between hunks. Inside a hunk the
        line counts of its @@ header say which lines belong to it, so an added
        line that starts with "++ " is content, not a header (#1383 review P2).
        """
        where, number, old_left, new_left = where_default, 0, 0, 0
        for raw in diff.splitlines():
            if old_left <= 0 and new_left <= 0:
                if raw.startswith("+++ "):
                    target = raw[4:].strip()
                    where = target[2:] if target.startswith("b/") else target
                    if where != "/dev/null":
                        self.name(where, where)
                    continue
                m = re.match(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", raw)
                if m:
                    old_left = int(m.group(1)) if m.group(1) is not None else 1
                    number = int(m.group(2))
                    new_left = int(m.group(3)) if m.group(3) is not None else 1
                continue
            if raw.startswith("+"):
                self.text(where, raw[1:], number)
                number += 1
                new_left -= 1
            elif raw.startswith("-"):
                old_left -= 1
            elif raw.startswith(" ") or raw == "":
                number += 1
                old_left -= 1
                new_left -= 1
            # "\ No newline at end of file" counts as no line.

    def metadata(self, items: list[dict]) -> None:
        """Pull request text, comments, release notes: [{"where", "text"}]."""
        for item in items:
            self.text(str(item["where"]), str(item.get("text") or ""), 0)

    def git_range(self, repo: Path, rev_range: str) -> None:
        """Commit messages, author and committer, and added lines of each commit."""
        if not re.fullmatch(r"[0-9A-Za-z_./^~-]+(?:\.\.[0-9A-Za-z_./^~-]+|\^!)?", rev_range):
            raise Refusal("the range has characters that a commit range never has")
        git = ["git", "-C", str(repo), "-c", "core.quotepath=off"]
        shas = subprocess.run(
            [*git, "rev-list", "--reverse", rev_range, "--"],
            check=True, capture_output=True, text=True,
        ).stdout.split()
        for sha in shas:
            meta = subprocess.run(
                [*git, "show", "-s", "--format=%an%n%ae%n%cn%n%ce%n%B", sha],
                check=True, capture_output=True, text=True,
            ).stdout
            self.text(f"commit {sha[:12]} message and people", meta, 0)
            patch = subprocess.run(
                [*git, "show", "--format=", "--no-ext-diff", "--no-textconv", "--unified=0", sha],
                check=True, capture_output=True, text=True, errors="replace",
            ).stdout
            self.unified_diff(f"commit {sha[:12]}", patch)


# --------------------------------------------------------------------------
# GitHub pull request as data (6b)


def scan_pull_request(scanner: Scanner, pr: dict, files: list[dict], commits: list[dict], fetch=None) -> None:
    """Read the API answers only. No pull request code runs.

    fetch(path) gives a file's bytes at the pull request head, as data. It is
    needed for a file with no patch (binary, or a diff too large for the API)
    and, under the public runner rule, for each changed workflow file, which
    is checked whole. Without it those files are "unchecked": not a pass.
    """
    scanner.metadata(
        [
            {"where": "pull request title", "text": pr.get("title")},
            {"where": "pull request body", "text": pr.get("body")},
            {"where": "pull request branch", "text": (pr.get("head") or {}).get("ref")},
        ]
    )
    for c in commits:
        sha = str(c.get("sha", ""))[:12]
        commit = c.get("commit") or {}
        people = "\n".join(
            str((commit.get(role) or {}).get(field) or "")
            for role in ("author", "committer")
            for field in ("name", "email")
        )
        scanner.text(f"commit {sha} message and people", f"{people}\n{commit.get('message') or ''}", 0)
    for f in files:
        name = str(f.get("filename"))
        if f.get("previous_filename"):
            scanner.name(name, str(f.get("previous_filename")))
        if f.get("status") == "removed":
            continue
        patch = f.get("patch")
        if patch is None:
            scanner.name(name, name)  # with a patch, its "+++ b/" header names it
        whole = patch is None or scanner.is_workflow(name)
        if patch is not None:
            scanner.unified_diff(name, f"+++ b/{name}\n{patch}")
        if whole:
            if fetch is None:
                scanner.findings.append(Finding(name, 0, "unchecked", "not-fetched"))
                continue
            data = fetch(name)
            if patch is None:
                scanner.blob(name, data)  # binary or too large: check all of it
            else:
                scanner.workflow(name, data.decode("utf-8", errors="replace").splitlines())


def rate_limit(runs: dict, limit: int, trusted: bool) -> tuple[bool, int]:
    """(allowed, count). runs = the API list of this workflow's runs by the
    triggering person in the window. A person with write access is trusted:
    they can read the private data already."""
    count = int(runs.get("total_count", 0))
    if trusted:
        return True, count
    return count <= limit, count


# --------------------------------------------------------------------------
# GitHub API reads. Read-only, with the job's own token. They fetch the pull
# request as data: no pull request code is checked out or run.

TRUSTED_PERMISSIONS = {"admin", "maintain", "write"}
HARD_LIMIT = 50  # a repository variable cannot raise the rate limit past this
MAX_PAGES = 30


def github_get(path: str, token: str, accept: str = "application/vnd.github+json", pages_max: int = MAX_PAGES):
    """GET one API path and follow "next" links. Returns the list of pages.
    pages_max=1 reads the first page only, for an answer such as total_count."""
    import urllib.request

    base = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
    url, pages = f"{base}/{path.lstrip('/')}", []
    for _ in range(pages_max):
        request = urllib.request.Request(url, headers={
            "Accept": accept, "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "platform-leak-guard",
        })
        with urllib.request.urlopen(request, timeout=30) as response:
            pages.append(json.loads(response.read().decode("utf-8")))
            link = response.headers.get("Link") or ""
        m = re.search(r'<([^>]+)>;\s*rel="next"', link)
        if not m or pages_max == 1:
            return pages
        url = m.group(1)
    raise Refusal(f"{path}: more than {MAX_PAGES} pages")


def github_raw(path: str, token: str) -> bytes:
    """One file's bytes from the contents API, as data. Bounded in size."""
    import urllib.request

    base = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
    request = urllib.request.Request(f"{base}/{path.lstrip('/')}", headers={
        "Accept": "application/vnd.github.raw", "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "platform-leak-guard",
    })
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read(MAX_FILE_BYTES + 1)


def head_fetcher(pr: dict, token: str):
    """fetch(path) for the head commit of the pull request (fork head too)."""
    import urllib.parse

    head = pr.get("head") or {}
    repo = (head.get("repo") or {}).get("full_name") or ""
    sha = str(head.get("sha") or "")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo) or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise Refusal("the pull request head has no repo or commit")
    return lambda path: github_raw(f"repos/{repo}/contents/{urllib.parse.quote(path)}?ref={sha}", token)


def fetch_pull_request(repo: str, number: int, token: str) -> tuple[dict, list, list]:
    pr = github_get(f"repos/{repo}/pulls/{number}", token)[0]
    files = [f for page in github_get(f"repos/{repo}/pulls/{number}/files?per_page=100", token) for f in page]
    commits = [c for page in github_get(f"repos/{repo}/pulls/{number}/commits?per_page=100", token) for c in page]
    if int(pr.get("changed_files") or 0) != len(files):
        raise Refusal("GitHub gave fewer files than the pull request has (over 3000?)")
    if int(pr.get("commits") or 0) != len(commits):
        raise Refusal("GitHub gave fewer commits than the pull request has (over 250?)")
    return pr, files, commits


def fetch_pull_request_text(repo: str, number: int, token: str) -> list[dict]:
    """Title, body, comments, reviews and review comments, for the trusted check."""
    pr = github_get(f"repos/{repo}/pulls/{number}", token)[0]
    items = [
        {"where": f"pull request {number} title", "text": pr.get("title")},
        {"where": f"pull request {number} body", "text": pr.get("body")},
    ]
    for kind, path in [
        ("comment", f"repos/{repo}/issues/{number}/comments?per_page=100"),
        ("review", f"repos/{repo}/pulls/{number}/reviews?per_page=100"),
        ("review comment", f"repos/{repo}/pulls/{number}/comments?per_page=100"),
    ]:
        for page in github_get(path, token):
            for item in page:
                items.append({"where": f"pull request {number} {kind} {item.get('id')}", "text": item.get("body")})
    return items


def actor_runs(repo: str, workflow: str, actor: str, since: str, token: str) -> dict:
    query = f"actor={actor}&created=%3E%3D{since}&per_page=1"
    return github_get(f"repos/{repo}/actions/workflows/{workflow}/runs?{query}", token, pages_max=1)[0]


def actor_trusted(repo: str, actor: str, token: str) -> bool:
    """Write access or more. Any error counts as not trusted (fail closed)."""
    try:
        answer = github_get(f"repos/{repo}/collaborators/{actor}/permission", token)[0]
    except Exception:  # noqa: BLE001 - an outside person often gives 404
        return False
    return answer.get("permission") in TRUSTED_PERMISSIONS


PLATFORM = "arcforgelabs/platform"
PLATFORM_ID = 1409878220


def ci_target(token: str) -> dict:
    """Resolve an authentic completed PR run from the trusted workflow event."""
    run_id = os.environ.get("CI_RUN", "")
    sha = os.environ.get("CI_HEAD", "")
    if not re.fullmatch("[1-9][0-9]*", run_id) or not re.fullmatch("[a-f0-9]{40}", sha):
        raise Refusal("invalid CI run or commit")
    run = github_get(f"repos/{PLATFORM}/actions/runs/{run_id}", token)[0]
    repo = run.get("repository") or {}
    actor = run.get("actor") or {}
    head_repo = run.get("head_repository") or {}
    if not (repo.get("id") == PLATFORM_ID and repo.get("full_name") == PLATFORM
            and repo.get("private") is False and run.get("id") == int(run_id)
            and run.get("run_attempt") and str(run["run_attempt"]) == os.environ.get("CI_ATTEMPT")
            and run.get("workflow_id") == 413289633 and run.get("path") == ".github/workflows/ci.yml"
            and run.get("event") == "pull_request" and run.get("status") == "completed"
            and run.get("conclusion") in {"success", "failure", "cancelled", "timed_out"}
            and run.get("head_sha") == sha and head_repo.get("id") and head_repo.get("full_name")
            and actor.get("id") and str(actor["id"]) == os.environ.get("GITHUB_ACTOR_ID")
            and actor.get("login") == os.environ.get("GITHUB_ACTOR")):
        raise Refusal("unexpected CI origin, attempt, actor or head")
    links = run.get("pull_requests")
    if not isinstance(links, list) or len(links) != 1:
        raise Refusal("CI must identify exactly one pull request")
    link = links[0]
    base = link.get("base") or {}
    head = link.get("head") or {}
    if not (type(link.get("number")) is int and link["number"] > 0 and link.get("id")
            and (base.get("repo") or {}).get("id") == PLATFORM_ID and base.get("ref") == "main"
            and re.fullmatch("[a-f0-9]{40}", base.get("sha") or "")
            and (head.get("repo") or {}).get("id") == head_repo["id"]
            and head.get("ref") and head["ref"] == run.get("head_branch") and head.get("sha") == sha):
        raise Refusal("CI pull request association changed")
    return run


def verify_target(run: dict, pr: dict) -> None:
    link = run["pull_requests"][0]
    base = pr.get("base") or {}
    head = pr.get("head") or {}
    if not (pr.get("id") == link["id"] and pr.get("number") == link["number"] and pr.get("state") == "open"
            and (base.get("repo") or {}).get("id") == PLATFORM_ID and base["repo"].get("full_name") == PLATFORM
            and base.get("ref") == "main" and base.get("sha") == link["base"]["sha"]
            and (head.get("repo") or {}).get("id") == run["head_repository"]["id"]
            and head["repo"].get("full_name") == run["head_repository"]["full_name"]
            and head.get("ref") == run["head_branch"] and head.get("sha") == run["head_sha"]):
        raise Refusal("pull request no longer matches the completed run")


def github_guard(args, rules: Rules) -> int:
    """6b in one step: rate limit, then read the pull request, then check it."""
    import datetime

    token = os.environ.get("GITHUB_TOKEN") or ""
    if not token:
        raise Refusal("GITHUB_TOKEN is empty")
    run = None
    if args.command == "ci-guard":
        run = ci_target(token)
        args.repo = PLATFORM
        args.pr = run["pull_requests"][0]["number"]
        args.actor = run["actor"]["login"]
        args.workflow = "leak-guard-ci.yml"
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.repo):
        raise Refusal("bad --repo")
    if not re.fullmatch(r"[A-Za-z0-9-]+(?:\[bot\])?", args.actor):
        raise Refusal("bad --actor")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+\.ya?ml", args.workflow):
        raise Refusal("bad --workflow")
    limit = min(args.limit, HARD_LIMIT)
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    trusted = actor_trusted(args.repo, args.actor, token)
    runs = actor_runs(args.repo, args.workflow, args.actor, since, token)
    if run and not (type(runs.get("total_count")) is int and runs["total_count"] > 0):
        raise Refusal("missing run count for CI actor")
    allowed, count = rate_limit(runs, limit, trusted)
    print(f"leak-guard rate limit: {count} run(s) by this person in 24 hours, limit {limit}, "
          f"{'write access' if trusted else 'outside person'}: {'allowed' if allowed else 'refused'}")
    deny = Names.ready(args.deny_list) if allowed else None
    scanner = Scanner(rules, deny, args.public_runners)
    pr, files, commits = fetch_pull_request(args.repo, args.pr, token)
    if run:
        verify_target(run, pr)
    scan_pull_request(scanner, pr, files, commits, head_fetcher(pr, token))
    if run:
        latest = github_get(f"repos/{args.repo}/pulls/{args.pr}", token)[0]
        verify_target(run, latest)
        if any(pr.get(k) != latest.get(k) for k in ("title", "body", "updated_at")):
            raise Refusal("pull request changed during review")
    code = report(scanner, hide_name_place=True)
    if not allowed:
        print("leak-guard: over the rate limit, so the name check did not run. "
              "It runs again on the next push after the window. A maintainer can run it now.")
        return 2
    return code


# --------------------------------------------------------------------------
# CLI


def load_names(args) -> Names | None:
    if not getattr(args, "names", False):
        return None
    return Names.ready(getattr(args, "deny_list", None))


def report(scanner: Scanner, hide_name_place: bool, out=None) -> int:
    out = out or sys.stdout
    findings = sorted(set(scanner.findings) if not hide_name_place else scanner.findings)
    names = [f for f in findings if f.kind == "name"]
    others = [f for f in findings if f.kind != "name"]
    for f in others:
        print(f.show(hide_name_place), file=out)
    if names:
        if hide_name_place:
            print(
                f"name/deny-list: {len(names)} match(es). The guard does not show where, on purpose. "
                "Remove real names of people and customers; a maintainer can run the trusted check.",
                file=out,
            )
        else:
            for f in sorted(set(names)):
                print(f.show(False), file=out)
    # Every finding blocks, "unchecked" too: what the guard cannot read, it
    # cannot pass.
    blocking = findings
    print(f"leak-guard: {len(blocking)} finding(s)", file=out)
    return 1 if blocking else 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--names", action="store_true",
                       help="check names: PLATFORM_DENY_KEY and the public-guard digest list; refuse when not ready")
        p.add_argument("--deny-list", type=Path, help="digest list (default: scripts/public-guard/deny-hashes.txt)")
        p.add_argument("--public-runners", action="store_true", help="workflows must use GitHub-hosted runners")
        p.add_argument("--hide-name-place", action="store_true", help="public output: name matches give a count only")

    scan = sub.add_parser("scan", help="trusted pre-publication check (6a)")
    common(scan)
    scan.add_argument("--tree", type=Path, action="append", default=[])
    scan.add_argument("--diff", type=Path, action="append", default=[])
    scan.add_argument("--metadata", type=Path, action="append", default=[])
    scan.add_argument("--git", type=Path)
    scan.add_argument("--range")
    scan.add_argument("--artifact", type=Path, action="append", default=[])

    prs = sub.add_parser("pr-scan", help="public CI guard over API answers (6b)")
    common(prs)
    prs.add_argument("--pr-json", type=Path, required=True)
    prs.add_argument("--files-json", type=Path, required=True)
    prs.add_argument("--commits-json", type=Path, required=True)
    prs.add_argument("--skip-names", action="store_true", help="over the rate limit: no name check")

    rl = sub.add_parser("rate-limit", help="decide if this person may ask the name check again")
    rl.add_argument("--runs-json", type=Path, required=True)
    rl.add_argument("--limit", type=int, required=True)
    rl.add_argument("--trusted", action="store_true")

    gg = sub.add_parser("github-guard", help="6b in one step: rate limit, read the pull request, check it")
    gg.add_argument("--deny-list", type=Path)
    gg.add_argument("--public-runners", action="store_true")
    gg.add_argument("--repo", required=True)
    gg.add_argument("--pr", type=int, required=True)
    gg.add_argument("--actor", required=True)
    gg.add_argument("--workflow", required=True)
    gg.add_argument("--limit", type=int, required=True)

    ci = sub.add_parser("ci-guard", help="check only the public PR attached to a completed CI run")
    ci.add_argument("--limit", type=int, required=True)
    ci.add_argument("--deny-list", type=Path)
    ci.add_argument("--public-runners", action="store_true", required=True)

    ft = sub.add_parser("fetch-pr-text", help="write pull request text and comments as metadata JSON")
    ft.add_argument("--repo", required=True)
    ft.add_argument("--pr", type=int, required=True)
    ft.add_argument("--out", type=Path, required=True)

    args = parser.parse_args(argv)
    try:
        if args.command == "rate-limit":
            allowed, count = rate_limit(json.loads(args.runs_json.read_text()), args.limit, args.trusted)
            print(f"leak-guard rate limit: {count} run(s) in the window, limit {args.limit}, "
                  f"{'trusted' if args.trusted else 'outside'} person: {'allowed' if allowed else 'refused'}")
            return 0 if allowed else 2

        if args.command == "fetch-pr-text":
            token = os.environ.get("GITHUB_TOKEN") or ""
            if not token or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.repo):
                raise Refusal("GITHUB_TOKEN is empty or --repo is bad")
            args.out.write_text(json.dumps(fetch_pull_request_text(args.repo, args.pr, token)))
            return 0
        rules = load_rules()
        if args.command in ("github-guard", "ci-guard"):
            return github_guard(args, rules)
        if args.command == "pr-scan":
            if args.names == args.skip_names:
                raise Refusal("the public guard needs --names, or --skip-names over the rate limit")
            deny = load_names(args)
            scanner = Scanner(rules, deny, args.public_runners)
            scan_pull_request(
                scanner,
                json.loads(args.pr_json.read_text()),
                json.loads(args.files_json.read_text()),
                json.loads(args.commits_json.read_text()),
            )
            code = report(scanner, args.hide_name_place)
            return 2 if args.skip_names and code == 0 else code

        deny = load_names(args)
        scanner = Scanner(rules, deny, args.public_runners)
        for tree in args.tree:
            scanner.path(tree, ".")
        for d in args.diff:
            scanner.unified_diff(str(d), d.read_text(encoding="utf-8", errors="replace"))
        for m in args.metadata:
            scanner.metadata(json.loads(m.read_text()))
        if args.range:
            if not args.git:
                raise Refusal("--range needs --git")
            scanner.git_range(args.git, args.range)
        for a in args.artifact:
            scanner.path(a, f"artifact {a.name}")
        return report(scanner, args.hide_name_place)
    except Refusal as error:
        print(f"leak-guard refused: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
