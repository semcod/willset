"""Before/after benchmark of the willset audit path.

Each side imports willset from its own source tree in a fresh process, so two
checkouts (for example main and a ticket worktree) are measured on identical
work. Sides alternate within every round and the report uses round medians.
Thread CPU time is reported next to wall time because fsync and host load make
wall time noisy. Keep --dir on a real disk: fsync on tmpfs is free.

  python3 operations/benchmarks/integrity.py --side before=/path/a/operations \
      --side after=/path/b/operations --rounds 5 --n 300 --check
"""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

TARGETS = [f"urn:willset:bench:t{i}" for i in range(10)]


def measure(source, n, directory):
    sys.path.insert(0, source)
    from willset.store import Store

    database = Path(tempfile.mkdtemp(dir=directory)) / "settings.sqlite"
    store = Store(database, create=True)
    samples = {"define": [], "set": [], "get": []}

    def timed(name, call):
        wall, cpu = time.perf_counter_ns(), time.thread_time_ns()
        call()
        samples[name].append(((time.perf_counter_ns() - wall) / 1000, (time.thread_time_ns() - cpu) / 1000))

    for i in range(n // 10):
        timed("define", lambda i=i: store.define(f"bench.option{i}", "object", {"enabled": False, "level": 0}, "benchmark option"))
    revisions = {}
    for i in range(n):
        target, key = TARGETS[i % len(TARGETS)], f"bench.option{i % (n // 10)}"
        expected = revisions.get((target, key), 0)
        value = {"enabled": i % 2 == 0, "level": i, "note": "x" * 64}
        timed("set", lambda: store.set(target, key, value, expected))
        revisions[(target, key)] = expected + 1
    for i in range(n):
        timed("get", lambda i=i: store.get(TARGETS[i % len(TARGETS)], f"bench.option{i % (n // 10)}"))
    result = {}
    if hasattr(store, "verify"):
        wall, cpu = time.perf_counter_ns(), time.thread_time_ns()
        report = store.verify()
        result["verify"] = {"wall_ms": (time.perf_counter_ns() - wall) / 1e6, "cpu_ms": (time.thread_time_ns() - cpu) / 1e6,
                            "ok": report["ok"], "records": report["records"]}
    store.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    pages = store.connection.execute("PRAGMA page_count").fetchone()[0] * store.connection.execute("PRAGMA page_size").fetchone()[0]
    store.close()
    for name, values in samples.items():
        result[name] = {"wall_p50_us": statistics.median(v[0] for v in values), "cpu_p50_us": statistics.median(v[1] for v in values),
                        "wall_p95_us": sorted(v[0] for v in values)[int(len(values) * 0.95) - 1]}
    result["bytes_per_set"] = pages / n
    return result


def _run_worker(directory, source, n):
    output = subprocess.run([sys.executable, "-I", "-B", __file__, "--dir", directory, "--side", "x=y", "--worker", source, str(n)],
                            check=True, capture_output=True, text=True).stdout
    return json.loads(output)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--side", action="append", required=True, help="name=path/to/operations")
    parser.add_argument("--n", type=int, default=300)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--dir", default=os.path.expanduser("~/.cache/willset-bench"))
    parser.add_argument("--check", action="store_true", help="exit 1 when 'after' regresses past the thresholds")
    parser.add_argument("--worker", nargs=2, metavar=("SOURCE", "N"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        os.makedirs(args.dir, exist_ok=True)
        print(json.dumps(measure(args.worker[0], int(args.worker[1]), args.dir)))
        return 0
    sides = dict(side.split("=", 1) for side in args.side)
    runs = {name: [] for name in sides}
    for _ in range(args.rounds):
        for name, source in sides.items():
            runs[name].append(_run_worker(args.dir, source, args.n))
    report = {}
    for name, results in runs.items():
        report[name] = {op: {metric: statistics.median(r[op][metric] for r in results) for metric in results[0][op]}
                        for op in ("define", "set", "get")}
        report[name]["bytes_per_set"] = statistics.median(r["bytes_per_set"] for r in results)
        if "verify" in results[0]:
            report[name]["verify"] = {"wall_ms": statistics.median(r["verify"]["wall_ms"] for r in results),
                                      "cpu_ms": statistics.median(r["verify"]["cpu_ms"] for r in results),
                                      "ok": all(r["verify"]["ok"] for r in results), "records": results[0]["verify"]["records"]}
    print(json.dumps(report, indent=1))
    if args.check and {"before", "after"} <= set(report):
        before, after = report["before"], report["after"]
        checks = {
            "set CPU <= 1.25x before": after["set"]["cpu_p50_us"] <= 1.25 * before["set"]["cpu_p50_us"],
            "define CPU <= 1.25x before": after["define"]["cpu_p50_us"] <= 1.25 * before["define"]["cpu_p50_us"],
            "get CPU <= 1.10x before": after["get"]["cpu_p50_us"] <= 1.10 * before["get"]["cpu_p50_us"],
            "storage <= 1.25x before": after["bytes_per_set"] <= 1.25 * before["bytes_per_set"],
            "verify passes": after.get("verify", {}).get("ok", False),
        }
        for name, ok in checks.items():
            print(("PASS " if ok else "FAIL ") + name, file=sys.stderr)
        return 0 if all(checks.values()) else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
