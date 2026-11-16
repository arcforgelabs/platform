#!/usr/bin/env python3
"""Leak guard: find real names, addresses and secret shapes in outbound text.

Platform#1306 step 6. One checker with two callers:

- 6a, the trusted pre-publication check (.github/workflows/prepublish-check.yml):
  it reads commits, pull request text, comments, the tree and built bundles
  before they go out. A public check cannot take back a public push.
- 6b, the public CI guard (.github/workflows/leak-guard.yml): it reads the
  pull request as data through the GitHub API. It never runs pull request
  code, and pull request code never gets the key.

Names are found by keyed hash. The deny list holds HMAC-SHA256 digests of
normalised name forms, made with a secret key. The list and the key never
hold or print a name. A reader without the key cannot test a guessed name
offline, and the public guard limits how often a person can ask it
(rate-limit). A finding never prints the matched text: only its kind, rule
and place.

Standard library only (Python 3.11 or later), so the trusted caller can run
it from a sparse checkout with no install step.

    leak-guard.py scan     [--key-env N --deny-env N] [--public-runners]
                           [--tree DIR] [--diff FILE] [--metadata FILE]
                           [--git DIR --range A..B] [--artifact PATH ...]
    leak-guard.py github-guard --repo R --pr N --actor A --workflow F --limit N ...
    leak-guard.py fetch-pr-text --repo R --pr N --out FILE
    leak-guard.py pr-scan  --pr-json F --files-json F --commits-json F ...
    leak-guard.py rate-limit --runs-json F --limit N [--trusted]
    leak-guard.py make-deny --key-env N < forms.txt > deny.txt
    leak-guard.py new-key  --out FILE

Exit codes: 0 clean, 1 findings, 2 refused (bad input, missing key, over the
rate limit). Every refusal fails closed.
"""
from __future__ import annotations

import argparse
import base64
import dataclasses
import gzip
import hashlib
import hmac
import io
import ipaddress
import json
import os
import re
import secrets
import subprocess
import sys
import tarfile
import tomllib
import unicodedata
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
RULES_FILE = HERE / "rules.toml"

DENY_FORMAT = "leak-guard-deny-v1"
# Longest name form, in words. The scanner looks at every run of 1 to
# MAX_WORDS words, so a deny form with more words could never match.
MAX_WORDS = 3
DIGEST_HEX = 32  # 128 bits of HMAC-SHA256
KEY_BYTES_MIN = 32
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
# Keyed name hashes


def normalise_words(text: str) -> list[str]:
    """Words of a text, folded so "José", "JOSE" and "jose" compare equal."""
    folded = unicodedata.normalize("NFKD", text.casefold())
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    return WORD.findall(folded)


def digest(key: bytes, form: str) -> str:
    return hmac.new(key, form.encode("utf-8"), hashlib.sha256).hexdigest()[:DIGEST_HEX]


def key_id(key: bytes) -> str:
    """Says which key made a deny list, so a mismatch fails closed."""
    return digest(key, "leak-guard key id v1")[:12]


def decode_key(raw: str) -> bytes:
    try:
        key = base64.b64decode(raw.strip(), validate=True)
    except ValueError as error:
        raise Refusal("the key is not base64") from error
    if len(key) < KEY_BYTES_MIN:
        raise Refusal(f"the key is shorter than {KEY_BYTES_MIN} bytes")
    return key


def deny_forms(line: str) -> list[str]:
    """The forms of one deny entry: its words with spaces, and joined."""
    words = normalise_words(line)
    if not words:
        return []
    if len(words) > MAX_WORDS:
        raise Refusal(f"a deny entry has more than {MAX_WORDS} words; list its parts")
    forms = [" ".join(words)]
    if len(words) > 1:
        forms.append("".join(words))
    return forms


def make_deny(key: bytes, lines: list[str]) -> str:
    digests = sorted({digest(key, f) for line in lines for f in deny_forms(line)})
    header = f"{DENY_FORMAT} key-id={key_id(key)} entries={len(digests)}"
    return "\n".join([header, *digests]) + "\n"


@dataclasses.dataclass(frozen=True)
class DenyList:
    key: bytes
    digests: frozenset[str]

    @classmethod
    def parse(cls, key: bytes, text: str) -> "DenyList":
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        if not lines:
            raise Refusal("the deny list is empty")
        head = dict(p.split("=", 1) for p in lines[0].split()[1:] if "=" in p)
        if not lines[0].startswith(DENY_FORMAT + " "):
            raise Refusal("the deny list has an unknown format")
        if head.get("key-id") != key_id(key):
            raise Refusal("the deny list was made with another key")
        body = lines[1:]
        if any(not re.fullmatch(rf"[0-9a-f]{{{DIGEST_HEX}}}", d) for d in body):
            raise Refusal("the deny list has a bad digest line")
        if head.get("entries") != str(len(body)):
            raise Refusal("the deny list entry count is wrong (cut short?)")
        return cls(key, frozenset(body))

    def matches(self, text: str) -> int:
        """How many runs of 1..MAX_WORDS words in text are on the list."""
        words = normalise_words(text)
        found = 0
        for i in range(len(words)):
            for n in range(1, MAX_WORDS + 1):
                if i + n > len(words):
                    break
                if digest(self.key, " ".join(words[i : i + n])) in self.digests:
                    found += 1
        return found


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
    def __init__(self, rules: Rules, deny: DenyList | None, public_runners: bool = False):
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

    def text(self, where: str, text: str, first_line: int = 1) -> None:
        workflow = self.public_runners and bool(WORKFLOW_PATH.search(where))
        lines = text.splitlines()
        for offset, line in enumerate(lines):
            self.line(where, first_line + offset if first_line else 0, line)
        if workflow:
            self.workflow(where, lines, first_line)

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
        """A file or archive member. Archives are opened; binary is skipped."""
        if len(data) > MAX_FILE_BYTES:
            self.findings.append(Finding(where, 0, "unchecked", "too-large"))
            return
        if depth < MAX_ARCHIVE_DEPTH and self._archive(where, data, depth):
            return
        if b"\0" in data[:8192]:
            # Binary: scan its printable strings, as `strings` would.
            for m in re.finditer(rb"[\x20-\x7e]{8,}", data):
                self.line(where, 0, m.group(0).decode("ascii"))
            return
        self.text(where, data.decode("utf-8", errors="replace"))

    def _archive(self, where: str, data: bytes, depth: int) -> bool:
        if data[:4] == b"PK\x03\x04":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                infos = [i for i in z.infolist() if not i.is_dir()]
                self._member_count(where, len(infos))
                for info in infos:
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
                if child.is_file() and ".git" not in child.relative_to(path).parts:
                    self.path(child, f"{label}/{child.relative_to(path)}")
        elif path.is_file():
            self.blob(label, path.read_bytes())

    def unified_diff(self, where_default: str, diff: str) -> None:
        """Only added lines count: a removed line is not published again."""
        where, number = where_default, 0
        for raw in diff.splitlines():
            if raw.startswith("+++ "):
                target = raw[4:].strip()
                where = target[2:] if target.startswith("b/") else target
                continue
            if raw.startswith("@@"):
                m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", raw)
                number = int(m.group(1)) if m else 0
                continue
            if raw.startswith("+"):
                self.text(where, raw[1:], number)
                number += 1
            elif raw.startswith(" "):
                number += 1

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


def scan_pull_request(scanner: Scanner, pr: dict, files: list[dict], commits: list[dict]) -> None:
    """Read the API answers only. No pull request code runs."""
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
        if f.get("status") == "removed":
            continue
        patch = f.get("patch")
        if patch is None:
            if int(f.get("additions") or 0) > 0:
                # A text diff too large for the API: the guard cannot see it.
                scanner.findings.append(Finding(name, 0, "unchecked", "no-patch"))
            continue
        scanner.unified_diff(name, f"+++ b/{name}\n{patch}")
        if f.get("previous_filename"):
            scanner.text(name, str(f.get("filename")), 0)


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


def github_get(path: str, token: str, accept: str = "application/vnd.github+json"):
    """GET one API path; follows "next" links. Returns (body, pages_json)."""
    import urllib.request

    base = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
    url, pages = f"{base}/{path.lstrip('/')}", []
    for _ in range(MAX_PAGES):
        request = urllib.request.Request(url, headers={
            "Accept": accept, "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "platform-leak-guard",
        })
        with urllib.request.urlopen(request, timeout=30) as response:
            pages.append(json.loads(response.read().decode("utf-8")))
            link = response.headers.get("Link") or ""
        m = re.search(r'<([^>]+)>;\s*rel="next"', link)
        if not m:
            return pages
        url = m.group(1)
    raise Refusal(f"{path}: more than {MAX_PAGES} pages")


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
    return github_get(f"repos/{repo}/actions/workflows/{workflow}/runs?{query}", token)[0]


def actor_trusted(repo: str, actor: str, token: str) -> bool:
    """Write access or more. Any error counts as not trusted (fail closed)."""
    try:
        answer = github_get(f"repos/{repo}/collaborators/{actor}/permission", token)[0]
    except Exception:  # noqa: BLE001 - an outside person often gives 404
        return False
    return answer.get("permission") in TRUSTED_PERMISSIONS


def github_guard(args, rules: Rules) -> int:
    """6b in one step: rate limit, then read the pull request, then check it."""
    import datetime

    token = os.environ.get("GITHUB_TOKEN") or ""
    if not token:
        raise Refusal("GITHUB_TOKEN is empty")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.repo):
        raise Refusal("bad --repo")
    if not re.fullmatch(r"[A-Za-z0-9-]+(?:\[bot\])?", args.actor):
        raise Refusal("bad --actor")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+\.ya?ml", args.workflow):
        raise Refusal("bad --workflow")
    limit = min(args.limit, HARD_LIMIT)
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    trusted = actor_trusted(args.repo, args.actor, token)
    allowed, count = rate_limit(actor_runs(args.repo, args.workflow, args.actor, since, token), limit, trusted)
    print(f"leak-guard rate limit: {count} run(s) by this person in 24 hours, limit {limit}, "
          f"{'write access' if trusted else 'outside person'}: {'allowed' if allowed else 'refused'}")
    deny = load_deny(args.key_env, args.deny_env) if allowed else None
    if allowed and deny is None:
        raise Refusal("the public guard needs the key and the deny list")
    scanner = Scanner(rules, deny, args.public_runners)
    pr, files, commits = fetch_pull_request(args.repo, args.pr, token)
    scan_pull_request(scanner, pr, files, commits)
    code = report(scanner, hide_name_place=True)
    if not allowed:
        print("leak-guard: over the rate limit, so the name check did not run. "
              "It runs again on the next push after the window. A maintainer can run it now.")
        return 2
    return code


# --------------------------------------------------------------------------
# CLI


def load_deny(key_env: str | None, deny_env: str | None) -> DenyList | None:
    if not key_env and not deny_env:
        return None
    if not key_env or not deny_env:
        raise Refusal("give both --key-env and --deny-env")
    key_raw, deny_raw = os.environ.get(key_env), os.environ.get(deny_env)
    if not key_raw or not deny_raw:
        raise Refusal(f"{key_env} or {deny_env} is empty: the name check cannot run")
    return DenyList.parse(decode_key(key_raw), deny_raw)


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
        p.add_argument("--key-env", help="environment variable with the base64 key")
        p.add_argument("--deny-env", help="environment variable with the deny list")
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
    scan.add_argument("--require-names", action="store_true", help="refuse when no key and deny list are given")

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
    gg.add_argument("--key-env", required=True)
    gg.add_argument("--deny-env", required=True)
    gg.add_argument("--public-runners", action="store_true")
    gg.add_argument("--repo", required=True)
    gg.add_argument("--pr", type=int, required=True)
    gg.add_argument("--actor", required=True)
    gg.add_argument("--workflow", required=True)
    gg.add_argument("--limit", type=int, required=True)

    ft = sub.add_parser("fetch-pr-text", help="write pull request text and comments as metadata JSON")
    ft.add_argument("--repo", required=True)
    ft.add_argument("--pr", type=int, required=True)
    ft.add_argument("--out", type=Path, required=True)

    md = sub.add_parser("make-deny", help="name forms on stdin, deny list on stdout")
    md.add_argument("--key-env", required=True)

    nk = sub.add_parser("new-key", help="write a new random key, mode 0600")
    nk.add_argument("--out", type=Path, required=True)

    args = parser.parse_args(argv)
    try:
        if args.command == "new-key":
            try:
                fd = os.open(args.out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError as error:
                raise Refusal(f"{args.out} exists; the guard never overwrites a key") from error
            with os.fdopen(fd, "w") as f:
                f.write(base64.b64encode(secrets.token_bytes(KEY_BYTES_MIN)).decode() + "\n")
            print(f"wrote a new key to {args.out}")
            return 0
        if args.command == "make-deny":
            key = decode_key(os.environ.get(args.key_env) or "")
            sys.stdout.write(make_deny(key, sys.stdin.read().splitlines()))
            return 0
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
        if args.command == "github-guard":
            return github_guard(args, rules)
        if args.command == "pr-scan":
            deny = None if args.skip_names else load_deny(args.key_env, args.deny_env)
            if deny is None and not args.skip_names:
                raise Refusal("the public guard needs the key and deny list, or --skip-names")
            scanner = Scanner(rules, deny, args.public_runners)
            scan_pull_request(
                scanner,
                json.loads(args.pr_json.read_text()),
                json.loads(args.files_json.read_text()),
                json.loads(args.commits_json.read_text()),
            )
            code = report(scanner, args.hide_name_place)
            return 2 if args.skip_names and code == 0 else code

        deny = load_deny(args.key_env, args.deny_env)
        if deny is None and args.require_names:
            raise Refusal("--require-names: no key and deny list")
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
