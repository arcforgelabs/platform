"""Run mock workspace plans without putting operational names in tracked paths."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

STACK = Path(__file__).resolve().parents[1]
TESTS = STACK / "tests"


def prepare(scratch):
    # A changed target must not silently change both the test and its expectation.
    source = (STACK / "reef-move.tf").read_text()
    matches = re.findall(r'(?m)^  reef_move +[=] terraform[.]workspace == "box-([a-z0-9]{6})"', source)
    if len(matches) != 1 or hashlib.sha256(matches[0].encode()).hexdigest() != "120008d53cbbe37167a0bf424e8d05387ef8bf9349bd8c41510883e814a0e14a":
        raise ValueError("Review the move test target")
    key = matches[0]
    fixture = scratch / "fixtures"
    fixture.mkdir()
    template = (TESTS / "fixtures/reef-move/c0mock.yaml").read_text()
    (fixture / f"{key}.yaml").write_text(template.replace("c0mock", key))
    suites = scratch / "state"
    shutil.copytree(TESTS / "state", suites)
    (suites / "reef-move").rename(suites / f"box-{key}")
    for case in suites.glob("*/*.tftest.hcl"):
        source = case.read_text()
        if "tests/fixtures/reef-move" in source:
            case.write_text(source.replace("tests/fixtures/reef-move", fixture.relative_to(STACK).as_posix())
                            .replace("c0mock", key))
    return sorted(path for path in suites.iterdir() if path.is_dir())


def main():
    with tempfile.TemporaryDirectory(dir=STACK, prefix="mock-workspaces-") as tmp:
        suites = prepare(Path(tmp))
        if not suites or not all(any(path.glob("*.tftest.hcl")) for path in suites):
            raise ValueError("Missing workspace tests")
        failed = 0
        for path in suites:
            result = subprocess.run(
                ["tofu", "test", f"-test-directory={path.relative_to(STACK)}"],
                cwd=STACK, env={**os.environ, "TF_WORKSPACE": path.name},
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            failed += result.returncode != 0
        print(f"Workspace suites: {len(suites)}, failed: {failed}")
        return int(bool(failed))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError):
        raise SystemExit("Could not prepare or run workspace tests") from None
