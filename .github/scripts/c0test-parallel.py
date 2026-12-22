"""Offline Go launcher. Preserve the pinned final command and its build manifest."""
import concurrent.futures
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys

GO_RUN = subprocess.run
RAW = "TestReviewRawStateProcess"


def patterns(names):
    if RAW not in names or not all(re.fullmatch(r"\w+", name) for name in names):
        raise ValueError("unexpected native test inventory")
    # Each nonempty subtest name belongs to exactly one of these sets.
    groups = [f"^{RAW}$/^{prefix}" for prefix in ("[a-i]", "[j-r]", "[^a-r]")]
    return groups + [f"^{name}$" for name in names if name != RAW]


def execute(args, workers):
    if not args[0].endswith("/c0testnative.test"):
        os.execv(args[0], args)
    names = subprocess.check_output([args[0], "-test.list=."], text=True).splitlines()

    def test(pattern):
        return GO_RUN([*args, "-test.run=" + pattern], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    with concurrent.futures.ThreadPoolExecutor(workers) as pool:
        for result in pool.map(test, patterns(names)):
            sys.stdout.buffer.write(result.stdout)
            result.check_returncode()
            if b"--- PASS: " not in result.stdout or b"no tests to run" in result.stdout:
                raise ValueError("empty native test shard")


def build():
    workers = min(8, len(os.sched_getaffinity(0)))
    print(f"Native Go workers: {workers}", flush=True)

    def launch(argv, **kw):
        if argv[0].endswith("/bin/go"):
            kw["env"].update(GOMAXPROCS=str(workers), GOGC="100", GOMEMLIMIT="1500MiB")
            parallel = [f"-p={workers}" if arg == "-p=1" else arg for arg in argv]
            if argv[1] == "build":
                # Compile into this copy's new private cache before the pinned final link.
                parallel[parallel.index("-o") + 1] = "/dev/null"
                GO_RUN(parallel, **kw)
            if argv[1] == "test":
                argv = parallel
                if "./internal/c0testnative" in argv:
                    argv.insert(2, f"-exec=/usr/bin/python3 -I {Path(__file__).resolve()} exec {workers}")
        return GO_RUN(argv, **kw)

    subprocess.run = launch
    try:
        runpy.run_path(str(Path.cwd() / "scripts/c0test-native/build.py"), run_name="__main__")
    finally:
        subprocess.run = GO_RUN


if __name__ == "__main__":
    if sys.argv[1] == "exec":
        execute(sys.argv[3:], int(sys.argv[2]))
    else:
        build()
