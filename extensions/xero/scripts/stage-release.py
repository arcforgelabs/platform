#!/usr/bin/env python3
"""Stage the reviewed, generic OpenClaw Xero package; never publish it."""
import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
CONNECTOR = ROOT / "connector"
TOP_LEVEL = ("package.json", "openclaw.plugin.json", "README.md", "LICENSE", "core.js", "setup.js", "dist/control-ui", "index.js", "shared-service.js", "oauth-app.example.json", "scripts/run-xero-mcp", "skills", "assets/icon.png")
FORBIDDEN_DOCS = {
    "ap-buildout-plan.md",
    "billing-tool-gap-review.md",
    "source-migration-notes.md",
    "implementation-plan.md",
    "plugin-architecture.md",
    "HANDOVER.md",
    "limits.md",
}
PUBLIC_DOCS = {"install.md", "oauth-mfa.md"}
# Leak guard: customer names live only in the keyed-hash deny list
# (scripts/public-guard/denylist.py), never in this file. Former customers stay
# listed there. A plain marker here is for a path, never a name.
STATIC_MARKERS = re.compile(r"~/repos/", re.I)


def deny_matcher():
    """The keyed-hash deny list. Without its key or its list, staging refuses."""
    spec = importlib.util.spec_from_file_location("denylist", REPO / "scripts" / "public-guard" / "denylist.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        return module.Matcher.ready()
    except module.NotReady as exc:
        raise ValueError(f"deny list not ready, refusing to stage: {exc}") from None


def copy_connector(dest: Path):
    for source in CONNECTOR.rglob("*"):
        rel = source.relative_to(CONNECTOR)
        if any(part in {"tests", "profile-pack", "__pycache__", ".pytest_cache"} for part in rel.parts):
            continue
        if rel.parts[0] == "reconciliation" or source.name == "xero_reconciliation.py":
            if source.is_dir():
                continue
            raise ValueError(f"Retired browser component cannot ship: {rel}")
        if source.is_file() and (
            source.name in FORBIDDEN_DOCS
            or source.suffix in {".pyc"}
            or rel.as_posix() == "README.md"
            or (rel.parts and rel.parts[0] == "docs" and source.name not in PUBLIC_DOCS)
        ):
            continue
        target = dest / rel
        if source.is_symlink():
            raise ValueError(f"symlink forbidden: connector/{rel}")
        if source.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)

def validate(root: Path, deny=None):
    deny = deny or deny_matcher()
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if path.is_symlink() or any(part in {".git", "node_modules", "sub-accounts", "profile-pack", "tests"} for part in rel.parts):
            raise ValueError(f"private/development path forbidden: {rel}")
        if path.is_file():
            text = path.read_text(errors="replace")
            if deny.hit(text) or STATIC_MARKERS.search(text):
                raise ValueError(f"customer marker in {rel}; content withheld")
            if path.name.lower() == "oauth-app.json":
                # Each customer configures their own Xero app; no client ID ships.
                raise ValueError(f"OAuth app config forbidden in package: {rel}")
            if path.name.lower() in {"account.md", ".env", "config.local.json", "connect-credential"}:
                raise ValueError(f"account/config payload forbidden: {rel}")
            if re.search(r"BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[A-Za-z0-9_]{30,}", text):
                raise ValueError(f"credential marker in {rel}")

def stage(output: Path):
    if output.exists():
        raise ValueError("Output must be a new directory")
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=all", "--", "."], cwd=REPO, text=True).strip()
    if dirty:
        raise ValueError("Commit package source and generated build changes before staging")
    output.mkdir(parents=True)
    for relative in TOP_LEVEL:
        source = ROOT / relative
        target = output / relative
        if source.is_dir():
            shutil.copytree(source, target)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    copy_connector(output / "connector")
    validate(output)
    package = json.loads((output / "package.json").read_text())
    manifest_version = json.loads((output / "openclaw.plugin.json").read_text()).get("version")
    if manifest_version != package.get("version") or not re.fullmatch(r"\d{4}\.(?:[1-9]|1[0-2])\.(?:0|[1-9]\d*)(?:-(?:beta\.)?[1-9]\d*)?", str(package.get("version"))):
        raise ValueError("package.json and openclaw.plugin.json must carry the same YYYY.M.PATCH version")
    package["files"] = ["connector", "core.js", "setup.js", "dist/control-ui", "index.js", "shared-service.js", "skills", "scripts", "openclaw.plugin.json", "README.md", "LICENSE", "assets/icon.png", "PROVENANCE.json"]
    (output / "package.json").write_text(json.dumps(package, indent=2) + "\n")
    provenance = {"sourceCommit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip(), "sourcePath": "extensions/xero", "files": {str(p.relative_to(output)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(output.rglob("*")) if p.is_file()}}
    (output / "PROVENANCE.json").write_text(json.dumps(provenance, indent=2) + "\n")
    print(output)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    stage(args.output.resolve())
