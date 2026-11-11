"""Print the one result manifest between the marker lines (platform#804).

    python3 manifest.py <suite dir> <out dir> <started>

It reads what each layer wrote under out/ and prints the numbers that two
runs of one plan compare. A missing file is null, never a guess.
"""
import json
import pathlib
import re
import sys
import time

BEGIN, END = "=== TESTBOX-MANIFEST BEGIN ===", "=== TESTBOX-MANIFEST END ==="
LAYERS = ("setup", "machine", "recommended-setup", "openclaw")


def read_json(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def grab(path, pattern, kind=float):
    try:
        m = re.search(pattern, path.read_text())
    except OSError:
        return None
    return kind(m.group(1)) if m else None


def fio(path, op):
    j = read_json(path)
    if not j:
        return None
    job = j["jobs"][0][op]
    return {"iops": round(job["iops"]), "p99_us": round(job["clat_ns"]["percentile"]["99.000000"] / 1000)}


def tail(path, n=15):
    """The end of a layer's log, so a reader without root on the gateway sees why."""
    try:
        return path.read_text(errors="replace").splitlines()[-n:]
    except OSError:
        return None


def median(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2] if xs else None


def build(here, out, started):
    status = {n: read_json(out / f"{n}.status.json") for n in LAYERS}
    for n, st in status.items():
        if st is not None:
            st["log_tail"] = tail(out / f"{n}.log")
    m_dir, g_dir, o_dir = out / "machine", out / "recommended-setup", out / "openclaw"
    box = read_json(m_dir / "box.json") or {}
    cpus = box.get("cpus")
    sandbox = read_json(g_dir / "sandbox.json") or {}
    try:
        log = (out / "openclaw.log").read_text(errors="replace")
    except OSError:
        log = ""
    kova = {f.stem: {"report": read_json(f) is not None, "pass": f"PASS kova {f.stem}" in log}
            for f in sorted((o_dir / "kova").glob("*.json"))}
    # No Kova record means upstream's tests did not run: the box has not passed.
    ok = all(s and s["exit"] == 0 for s in status.values()) and bool(kova)
    return {
        "schema": "arcforge.testbox.manifest.v1",
        "status": "pass" if ok else "fail",
        "plan": read_json(here / "plan.json"),
        "context": read_json(here / "context.json"),
        "started": started,
        "finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "layers": status,
        "machine": {
            **box,
            "sysbench_cpu_eps_1": grab(m_dir / "sysbench-cpu-1.txt", r"events per second:\s+([\d.]+)"),
            "sysbench_cpu_eps_all": grab(m_dir / f"sysbench-cpu-{cpus}.txt", r"events per second:\s+([\d.]+)") if cpus else None,
            "sysbench_memory_mib_s": grab(m_dir / "sysbench-memory.txt", r"\(([\d.]+) MiB/sec\)"),
            "fio_fsync_write": fio(m_dir / "fio-fsync.json", "write"),
            "fio_randread": fio(m_dir / "fio-randread.json", "read"),
            "7z_total_mips": grab(m_dir / "7z.txt", r"Tot:\s+\d+\s+\d+\s+(\d+)", int),
        },
        "recommended-setup": {
            "image_build_ms": sandbox.get("image_build_ms"),
            "container_start_ms_median": median(sandbox.get("container_start_ms", [])),
            "container_start_ms_max": max(sandbox.get("container_start_ms", []) or [None]),
        },
        "openclaw": {
            "versions": read_json(o_dir / "versions.json"),
            "kova": kova,
            "kova_log_tail": tail(o_dir / "kova.log", 30),
            "sqlite_smoke": read_json(o_dir / "sqlite-smoke.json"),
        },
    }


def main(argv):
    here, out, started = pathlib.Path(argv[1]), pathlib.Path(argv[2]), argv[3]
    print(BEGIN)
    print(json.dumps(build(here, out, started), indent=2, default=str))
    print(END)


if __name__ == "__main__":
    main(sys.argv)
