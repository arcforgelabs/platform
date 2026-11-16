#!/usr/bin/env python3
"""Keyed-hash deny list: names that must never reach public text.

The list holds HMAC-SHA256 digests, never a name. Without the key, a reader
cannot test a guessed name against it. The key and the plain terms are
private: the terms come from the customer files and one extra terms file in
the private repo (customers/deny-terms.txt); the key is a secret
(docs/secrets/register.toml, row public-guard-deny-key).

A term is folded to its letters and digits: "Acme Pty Ltd", "acme-pty-ltd"
and "acmeptyltd" all give the same digest. A text matches when any run of 1
to NGRAM words in it folds to a listed term.

    denylist.py check PATH...           exit 1 on a match, 2 when not ready
    denylist.py build --terms FILE [--customers DIR] [--output FILE]

The key is PLATFORM_DENY_KEY: at least 32 bytes as hex. Every caller fails
closed: no key, a key that fails the list's key-check line, or an empty list
is an error, never a pass. A match prints
the file and line only, so the check never echoes a name into a log.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIST = HERE / "deny-hashes.txt"
NGRAM = 4
CONTEXT = b"arcforge-deny-v1\0"
# The list's first data line is "key-check <digest>": the HMAC of this fixed
# string. A wrong key would match nothing (fail open), so it refuses instead.
KEY_CHECK = "arcforge-deny-key-check"
DIGEST_CHARS = 32
WORD = re.compile(r"[a-z0-9]+")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")
# Our own and example domains are public; they are never deny terms.
OWN_DOMAINS = ("arcforge.au", "arcforge.space", "example.com", "example.org", "example.test")


class NotReady(Exception):
    """The key or the list is missing: the check cannot run, so it refuses."""


def fold(term: str) -> str:
    return "".join(WORD.findall(term.lower()))


def digest(key: bytes, term: str) -> str:
    return hmac.new(key, CONTEXT + fold(term).encode(), hashlib.sha256).hexdigest()[:DIGEST_CHARS]


def load_key(environ=os.environ) -> bytes:
    raw = environ.get("PLATFORM_DENY_KEY", "").strip()
    if not raw:
        raise NotReady("PLATFORM_DENY_KEY is not set")
    try:
        key = bytes.fromhex(raw)
    except ValueError:
        raise NotReady("PLATFORM_DENY_KEY is not hex") from None
    if len(key) < 32:
        raise NotReady("PLATFORM_DENY_KEY is shorter than 32 bytes")
    return key


def key_check(key: bytes) -> str:
    return hmac.new(key, b"key-check\0" + KEY_CHECK.encode(), hashlib.sha256).hexdigest()[:DIGEST_CHARS]


def load_list(path: Path = LIST, key: bytes = None) -> frozenset:
    """The digests. With key, the list's key-check line must match it."""
    if not path.is_file():
        raise NotReady(f"no deny list at {path}")
    hashes = set()
    check = None
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("key-check "):
            check = line.split(" ", 1)[1].strip()
            continue
        if not re.fullmatch(r"[0-9a-f]{%d}" % DIGEST_CHARS, line):
            raise NotReady(f"bad line in {path.name}")
        hashes.add(line)
    if not hashes:
        raise NotReady(f"{path.name} is empty: build it with the key first")
    if check is None:
        raise NotReady(f"{path.name} has no key-check line")
    if key is not None and not hmac.compare_digest(check, key_check(key)):
        raise NotReady("PLATFORM_DENY_KEY is not the key this list was built with")
    return frozenset(hashes)


class Matcher:
    def __init__(self, key: bytes, hashes: frozenset):
        self.key = key
        self.hashes = hashes
        self.seen = {}

    @classmethod
    def ready(cls, path: Path = LIST, environ=os.environ) -> "Matcher":
        key = load_key(environ)
        return cls(key, load_list(path, key))

    def hit(self, text: str) -> bool:
        words = WORD.findall(text.lower())
        for size in range(1, NGRAM + 1):
            for i in range(len(words) - size + 1):
                gram = "".join(words[i:i + size])
                if gram not in self.seen:
                    self.seen[gram] = digest(self.key, gram) in self.hashes
                if self.seen[gram]:
                    return True
        return False

    def lines(self, text: str) -> list:
        """Line numbers (from 1) that hold a listed term."""
        return [n for n, line in enumerate(text.splitlines(), 1) if self.hit(line)]


def customer_terms(folder: Path) -> list:
    """Real names from customers/*.yaml: display_name, legal_name, staff mail."""
    terms = []
    for path in sorted(folder.glob("*.yaml")):
        for line in path.read_text().splitlines():
            m = re.match(r"\s*(display_name|legal_name|email_domain):\s*(.+?)\s*(?:#.*)?$", line)
            if m:
                terms.append(m.group(2).strip("\"'"))
            for email in EMAIL.finditer(line):
                domain = email.group(1).lower()
                if domain.endswith(OWN_DOMAINS):
                    continue
                terms.append(email.group(0))
                terms.append(domain.split(".")[0])
    return terms


def read_terms(path: Path) -> list:
    return [t.strip() for t in path.read_text().splitlines() if t.strip() and not t.lstrip().startswith("#")]


def build(key: bytes, terms: list) -> str:
    folded = sorted({fold(t) for t in terms if fold(t)})
    hashes = sorted({digest(key, t) for t in folded})
    head = ("# Keyed-hash deny list (scripts/public-guard/denylist.py). No names here:\n"
            "# each line is HMAC-SHA256 of one folded term. Rebuild with `denylist.py build`.\n")
    return head + f"key-check {key_check(key)}\n" + "".join(h + "\n" for h in hashes)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    check = sub.add_parser("check", help="scan files; exit 1 on a match")
    check.add_argument("paths", nargs="+", type=Path)
    check.add_argument("--list", type=Path, default=LIST)
    make = sub.add_parser("build", help="write the hash list from private terms")
    make.add_argument("--terms", type=Path, required=True)
    make.add_argument("--customers", type=Path)
    make.add_argument("--output", type=Path, default=LIST)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "build":
            terms = read_terms(args.terms) + (customer_terms(args.customers) if args.customers else [])
            args.output.write_text(build(load_key(), terms))
            print(f"{args.output}: {len({fold(t) for t in terms if fold(t)})} terms")
            return 0
        matcher = Matcher.ready(args.list)
    except NotReady as exc:
        print(f"deny list not ready: {exc}", file=sys.stderr)
        return 2
    found = 0
    for root in args.paths:
        for path in sorted(root.rglob("*")) if root.is_dir() else [root]:
            if not path.is_file() or path.is_symlink():
                continue
            text = path.read_text(errors="replace")
            for n in matcher.lines(text):
                print(f"{path}:{n}: deny-list match (term withheld)")
                found += 1
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
