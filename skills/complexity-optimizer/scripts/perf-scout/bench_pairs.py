"""Interleaved base/branch benchmark, the same on macOS and inside Linux containers.

usage: bench_pairs.py --pairs N --base "CMD" --branch "CMD" [--base-cwd D] [--branch-cwd D]
                      [--warmup K] [--metrics a,b] [--digest] --out FILE.csv

Each side has its own full command, so each side picks its own interpreter or build
(e.g. /base/.venv-linux/bin/python bench.py). Wall time is measured around the child
process only. peak_rss_mib is the largest resident set of one process: the child, or
the largest descendant it waited for (getrusage semantics). It is NOT the summed
memory of parallel workers, and it excludes GPU memory.

--metrics names values the child measures itself, printed on stdout as one line
`BENCH name=value name=value`. Use it when startup or data loading dominates the
process: e.g. `inner_s` (the timed call alone) and `rss_delta_mib` (how much the call
raised the peak RSS). Every listed metric must appear in every run.
--digest: the child also prints one line `DIGEST <hash>` of its output (e.g. md5 of the
results the user reads). Every measured run of both sides must print the same hash, or
the script reports "outputs differ" and exits 1: a speedup that changes output is a bug.
Exit 1 if any warm-up or measured run fails or a sample is invalid.
"""
import argparse, csv, math, os, platform, shlex, subprocess, sys, tempfile, time

RSS_UNIT_BYTES = 1 if sys.platform == "darwin" else 1024  # ru_maxrss: bytes on macOS, KiB on Linux
RESERVED_COLUMNS = {"pair", "side", "wall_s", "cpu_s", "peak_rss_mib", "digest", "exit"}


def run_once(cmd, cwd):
    with tempfile.TemporaryFile() as err_file:  # a file, not a pipe: a chatty stderr cannot block the child
        start = time.perf_counter()
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=err_file)
        out = proc.stdout.read().decode(errors="replace")  # drain before wait so the pipe never blocks the child
        _, status, usage = os.wait4(proc.pid, 0)
        wall = time.perf_counter() - start
        err_file.seek(0)
        err = err_file.read().decode(errors="replace")[-400:]
    code = os.waitstatus_to_exitcode(status)
    cpu = usage.ru_utime + usage.ru_stime  # same scope as ru_maxrss: the child plus descendants it waited for
    return wall, cpu, usage.ru_maxrss * RSS_UNIT_BYTES / 2**20, code, err, out


def child_metrics(stdout, names):
    found = {}
    for line in stdout.splitlines():
        if line.startswith("BENCH "):
            found.update(kv.split("=", 1) for kv in line.split()[1:])
    missing = [n for n in names if n not in found]
    if missing:
        raise ValueError(f"child did not print BENCH {', '.join(missing)}")
    values = [float(found[n]) for n in names]
    if not all(math.isfinite(v) for v in values):
        raise ValueError("child printed a non-finite metric")
    return values


def child_digest(stdout):
    digests = [line.split(maxsplit=1)[1].strip() for line in stdout.splitlines() if line.startswith("DIGEST ")]
    if len(digests) != 1:
        raise ValueError(f"child printed {len(digests)} DIGEST lines, expected 1")
    return digests[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, required=True)
    ap.add_argument("--warmup", type=int, default=1, help="unreported runs per side; 0 for cold-start cases")
    ap.add_argument("--base", required=True); ap.add_argument("--branch", required=True)
    ap.add_argument("--base-cwd", default="."); ap.add_argument("--branch-cwd", default=".")
    ap.add_argument("--metrics", default="", help="comma-separated names the child prints as BENCH name=value")
    ap.add_argument("--digest", action="store_true", help="child prints DIGEST <hash>; all runs must match")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.pairs < 1 or a.warmup < 0:
        ap.error("--pairs must be >= 1 and --warmup >= 0")
    metric_names = [m for m in a.metrics.split(",") if m]
    clashing = RESERVED_COLUMNS.intersection(metric_names)
    if clashing:  # a duplicate CSV column would let the child's value replace the kit's in summarize.py
        ap.error(f"--metrics cannot reuse the kit's columns: {', '.join(sorted(clashing))}")
    sides = {"base": (shlex.split(a.base), a.base_cwd), "branch": (shlex.split(a.branch), a.branch_cwd)}

    for name, (cmd, cwd) in sides.items():
        for _ in range(a.warmup):
            *_, code, err, _ = run_once(cmd, cwd)
            if code != 0:
                sys.exit(f"warm-up failed on {name} (exit {code}): {err}")

    failed = False
    digests = {"base": set(), "branch": set()}
    with open(a.out, "w", newline="") as f:
        f.write(f"# {platform.system()} {platform.machine()} python {platform.python_version()} warmup={a.warmup}\n")
        digest_col = ["digest"] if a.digest else []
        w = csv.writer(f); w.writerow(["pair", "side", "wall_s", "cpu_s", "peak_rss_mib", *metric_names, *digest_col, "exit"])
        for i in range(1, a.pairs + 1):
            order = ("base", "branch") if i % 2 else ("branch", "base")  # alternate who goes first
            for name in order:
                wall, cpu, rss, code, err, out = run_once(*sides[name])
                extra = [""] * len(metric_names)
                digest = ""
                if code == 0:
                    try:
                        extra = [f"{v:.6g}" for v in child_metrics(out, metric_names)]
                        if a.digest:
                            digest = child_digest(out)
                            digests[name].add(digest)
                    except ValueError as e:
                        code, err = 99, str(e)
                # The digest travels with each sample so summarize.py can refuse a CSV whose outputs differ.
                w.writerow([i, name, f"{wall:.4f}", f"{cpu:.4f}", f"{rss:.1f}", *extra, *([digest] if a.digest else []), code])
                f.flush()
                if code != 0:
                    failed = True; print(f"pair {i} {name} exit {code}: {err}", file=sys.stderr)
    if a.digest and len(digests["base"] | digests["branch"]) > 1:
        failed = True
        print(f"outputs differ: base {sorted(digests['base'])} branch {sorted(digests['branch'])}", file=sys.stderr)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
