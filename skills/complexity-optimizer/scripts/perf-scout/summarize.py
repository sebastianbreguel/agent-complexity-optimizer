"""CSV from bench_pairs.py -> body-table rows for references/perf-scout/measure.md: one row per metric,
p50 / p80 / p95 for base and branch, plus the p50 change.

usage: summarize.py <csv> <case> <environment>
Refuses: fewer than 10 pairs, unknown sides, failed runs, non-finite values,
negative times or RSS, incomplete pairs, and (with a digest column) missing or differing digests.
"""
import csv, math, statistics, sys

MIN_PAIRS = 10
path, case, env = sys.argv[1:4]
rows = list(csv.DictReader(l for l in open(path) if not l.startswith("#")))
if not rows:
    sys.exit("no samples")
metrics = [c for c in rows[0] if c not in ("pair", "side", "exit", "digest")]
if "digest" in rows[0]:
    found = {r["digest"] for r in rows}
    if "" in found or len(found) != 1:
        sys.exit(f"outputs differ or a digest is missing: {sorted(found)}")
pairs = {}
for r in rows:
    if r["side"] not in ("base", "branch"):
        sys.exit(f"unknown side {r['side']!r}")
    if r["exit"] != "0":
        sys.exit(f"pair {r['pair']} {r['side']} exited {r['exit']}: not a valid sample")
    values = {m: float(r[m]) for m in metrics}
    if any(not math.isfinite(v) or (v < 0 and m != "rss_delta_mib") for m, v in values.items()):
        sys.exit(f"invalid value in pair {r['pair']}")
    if r["side"] in pairs.setdefault(r["pair"], {}):
        sys.exit(f"pair {r['pair']} has two {r['side']} samples")
    pairs[r["pair"]][r["side"]] = values
if any(len(p) != 2 for p in pairs.values()):
    sys.exit("incomplete pair: every pair needs one base and one branch sample")
if len(pairs) < MIN_PAIRS:
    sys.exit(f"{len(pairs)} pairs: p80/p95 need at least {MIN_PAIRS} per side")


def percentiles(side, metric):
    cuts = statistics.quantiles([p[side][metric] for p in pairs.values()], n=100, method="inclusive")
    return cuts[49], cuts[79], cuts[94]


UNIT = {"wall_s": ("process wall", "s", 1), "inner_s": ("call time", "ms", 1e3),
        "cpu_s": ("process CPU, user+sys", "s", 1),
        "peak_rss_mib": ("process peak RSS", "MiB", 1), "rss_delta_mib": ("peak RSS raised by call", "MiB", 1)}
for m in metrics:
    label, unit, scale = UNIT.get(m, (m, "", 1))
    base, branch = (tuple(v * scale for v in percentiles(s, m)) for s in ("base", "branch"))
    fmt = lambda t: " / ".join(f"{v:.3g}" for v in t)
    change = f"{(branch[0] - base[0]) / abs(base[0]):+.0%}" if base[0] else "n/a"
    print(f"| {case} | {env} | {len(pairs)} | {label} ({unit}) | {fmt(base)} | {fmt(branch)} | {change} |")
