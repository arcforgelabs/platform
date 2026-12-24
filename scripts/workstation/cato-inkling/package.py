#!/usr/bin/env python3
"""Package the Linux half of a pinned Arc Forge release for Cato in WSL."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

CODEX_VENDOR = "package/node_modules/@openai/codex-linux-x64/vendor/x86_64-unknown-linux-musl"
CODEX = f"{CODEX_VENDOR}/bin/codex"
EXECUTABLES = {
    "bin/bun",
    "package/node_modules/@openai/codex/bin/codex.js",
    CODEX,
    f"{CODEX_VENDOR}/bin/codex-code-mode-host",
    f"{CODEX_VENDOR}/codex-path/rg",
    f"{CODEX_VENDOR}/codex-resources/bwrap",
    f"{CODEX_VENDOR}/codex-resources/voice/bin/codex-voice-host",
}


def package(source, output):
    pin = json.loads((Path(__file__).resolve().parents[3] / "components/openclaw-windows-desktop/release.json").read_text())
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip()
    if commit != pin["upstreamCommit"]:
        raise ValueError("Source differs from the desktop release")
    root = source / "apps/linux/src-tauri/target/desktop-runtime"
    manifest = json.loads((root / "manifest.json").read_text())
    if (manifest["platform"], manifest["arch"], manifest["runtime"]["flavor"]) != ("linux", "x64", "jit"):
        raise ValueError("Expected Linux x64 JIT")
    header = b"OPENCLAW-BUN-RUNTIME-V1\n"
    output.mkdir(parents=True, exist_ok=True)
    name = "cato-openclaw-runtime-" + pin["version"] + ".tar.gz"
    with tempfile.TemporaryDirectory(dir=output) as work:
        stage = Path(work)
        for name_in, digest in manifest["files"].items():
            path = Path(name_in)
            if path.is_absolute() or ".." in path.parts or not (name_in == "bin/bun" or name_in.startswith("package/node_modules/")):
                raise ValueError(name_in)
            data = (root / path).read_bytes()
            if not data.startswith(header) or hashlib.sha256(data[len(header):]).hexdigest() != digest:
                raise ValueError("Invalid runtime file " + name_in)
            dest = stage / path if name_in == "bin/bun" else stage / "share/arcforge-openclaw" / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data[len(header):])
            dest.chmod(0o755 if name_in in EXECUTABLES else 0o644)
        core = stage / "share/arcforge-openclaw/package/node_modules/openclaw"
        if "v" + json.loads((core / "package.json").read_text())["version"] != pin["upstreamTag"]:
            raise ValueError("Unexpected core version")
        subprocess.run([stage / "bin/bun", core / "openclaw.mjs", "--version"], check=True)
        subprocess.run([stage / "share/arcforge-openclaw" / CODEX, "--version"], check=True)
        with tarfile.open(stage / name, "w:gz", compresslevel=3) as archive:
            for directory in ("bin", "share"):
                archive.add(stage / directory, arcname=directory)
        (stage / name).rename(output / name)
    with (output / name).open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    (output / (name + ".sha256")).write_text(f"{checksum}  {name}\n")

if __name__ == "__main__":
    package(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
