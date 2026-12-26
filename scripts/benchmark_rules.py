#!/usr/bin/env python3
"""Measure the before/after pair of every linter rule and write docs/benchmarks.md.

Each file in benchmarks/rules/ is named after its rule and has the slow version (`before`), the fix (`after`)
and an input of any size. tests/test_rule_benchmarks.py proves on every push that the linter flags only
`before` and that both return the same. This script adds the times, which depend on the machine.

Usage:
  uv run --python 3.13 --with numpy,scipy,pandas,numba python scripts/benchmark_rules.py   # all; writes the page
  python3 scripts/benchmark_rules.py --rule nested-loop                                    # one; writes nothing
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import shutil
import statistics
import subprocess
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parent.parent
PAIRS_FOLDER = ROOT / "benchmarks" / "rules"
RESULTS = ROOT / "benchmarks" / "rules-results.json"
TARGET = ROOT / "docs" / "benchmarks.md"
JS_RUNNER = ROOT / "scripts" / "benchmark_pair.js"
GO_RUNNER = ROOT / "scripts" / "benchmark_pair.go"

SMALL_N = 10
REPEATS = 5
MIN_SAMPLE_SECONDS = 0.02  # a sample repeats the call until it lasts this long, so the clock's resolution doesn't matter

NOT_MEASURED = {
    "jit-without-cache": "The cost is paid by each new process, not by the call. Merged fix: 2.71 s to 0.17 s in TutteInstitute/datamapplot#233.",
    "defer-in-loop": "The cost is open files and locks until the function returns, not time.",
    "render-derived-work": "Needs a React render to mean anything; profile the component instead.",
    "render-identity-churn": "Needs a React render to mean anything; profile the component instead.",
}


@dataclass(frozen=True)
class Timing:
    n: int
    before_seconds: float  # per call, median of REPEATS samples
    after_seconds: float


@dataclass(frozen=True)
class Result:
    rule: str
    task: str
    small: Timing
    half: Timing
    full: Timing


def load_pair(path: Path) -> ModuleType:
    """Import a pair by path: rule names have hyphens. Raises ModuleNotFoundError when it needs NumPy and it isn't there."""
    spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# -- one runner per language ------------------------------------------------------


def seconds_per_call(run: Callable[[int], float]) -> float:
    """`run(calls)` returns the seconds that many calls took."""
    calls = 1
    while (seconds := run(calls)) < MIN_SAMPLE_SECONDS:
        calls *= 2
    return seconds / calls


def time_both_sides(run: Callable[[str, int], float], n: int) -> Timing:
    """Median of samples taken in turns, so a slow moment of the machine hits both sides."""
    samples: dict[str, list[float]] = {"before": [], "after": []}
    for _ in range(REPEATS):
        for side, taken in samples.items():
            taken.append(seconds_per_call(lambda calls, side=side: run(side, calls)))
    return Timing(n, statistics.median(samples["before"]), statistics.median(samples["after"]))


def time_python(path: Path, sizes: Sequence[int]) -> list[Timing]:
    module = load_pair(path)

    def timing(n: int) -> Timing:
        arguments = module.make_input(n)

        def run(side: str, calls: int) -> float:
            function = getattr(module, side)
            start = time.perf_counter()
            for _ in range(calls):
                function(*arguments)
            return time.perf_counter() - start

        return time_both_sides(run, n)

    return [timing(n) for n in sizes]


def time_javascript(path: Path, sizes: Sequence[int]) -> list[Timing]:
    command = ["node", str(JS_RUNNER), "time", str(path), str(MIN_SAMPLE_SECONDS), str(REPEATS), *map(str, sizes)]
    return [Timing(**row) for row in json.loads(subprocess.run(command, check=True, capture_output=True, text=True).stdout)]


def run_go(path: Path, *arguments: str) -> list[dict]:
    """Build the pair together with its runner, which Go wants in the same folder."""
    with tempfile.TemporaryDirectory() as folder:
        for source in (path, GO_RUNNER):
            shutil.copy(source, folder)
        command = ["go", "run", path.name, GO_RUNNER.name, *arguments]
        return json.loads(subprocess.run(command, cwd=folder, check=True, capture_output=True, text=True).stdout)


def time_go(path: Path, sizes: Sequence[int]) -> list[Timing]:
    return [Timing(**row) for row in run_go(path, "time", str(MIN_SAMPLE_SECONDS), str(REPEATS), *map(str, sizes))]


SHELL_RUNNER = """
source "$1"; side=$2; calls=$3; paths=()
for ((i = 0; i < $4; i++)); do paths+=("some/folder/file $i.txt"); done
TIMEFORMAT=%3R
time for ((call = 0; call < calls; call++)); do "$side" "${paths[@]}"; done
"""


def run_shell(path: Path, side: str, calls: int, n: int) -> subprocess.CompletedProcess[str]:
    command = ["bash", "-c", SHELL_RUNNER, "bash", str(path), side, str(calls), str(n)]
    return subprocess.run(command, check=True, capture_output=True, text=True)


def time_shell(path: Path, sizes: Sequence[int]) -> list[Timing]:
    def timing(n: int) -> Timing:
        def run(side: str, calls: int) -> float:
            printed_seconds = run_shell(path, side, calls, n).stderr
            return float(printed_seconds.replace(",", "."))  # some locales print 0,123

        return time_both_sides(run, n)

    return [timing(n) for n in sizes]


TIMERS = {".py": time_python, ".js": time_javascript, ".go": time_go, ".sh": time_shell}


# -- the pairs ---------------------------------------------------------------------


def pairs() -> dict[str, Path]:
    return {path.stem: path for path in sorted(PAIRS_FOLDER.iterdir()) if path.suffix in TIMERS}


def full_size(path: Path) -> int:
    line = next(line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith(("N = ", "N=", "const N = ")))
    return int(line.split("=")[1].strip(" ;"))


def task(path: Path) -> str:
    """The first comment or docstring line of a pair."""
    description_line = 1 if path.suffix == ".sh" else 0  # below the shebang
    return path.read_text(encoding="utf-8").splitlines()[description_line].strip('"/# ')


def measure(rule: str, path: Path) -> Result:
    n = full_size(path)
    small, half, full = TIMERS[path.suffix](path, (min(SMALL_N, n // 4), n // 2, n))
    return Result(rule, task(path), small, half, full)


# -- the page ----------------------------------------------------------------------


def duration_label(seconds: float) -> str:
    for limit, unit, scale in ((1e-6, "ns", 1e9), (1e-3, "µs", 1e6), (1, "ms", 1e3)):
        if seconds < limit:
            return f"{seconds * scale:.3g} {unit}"
    return f"{seconds:.3g} s"


def speedup_label(ratio: float) -> str:
    return f"{ratio:,.0f}x" if ratio >= 10 else f"{ratio:.1f}x"


def render(measured: dict) -> str:
    results = [Result(**{**row, **{size: Timing(**row[size]) for size in ("small", "half", "full")}}) for row in measured["results"]]
    lines = [
        "<!-- Generated by scripts/benchmark_rules.py. Edit benchmarks/rules/ and run it again. -->",
        "",
        "# What each rule is worth",
        "",
        "Each rule below has a runnable pair in [`benchmarks/rules/`](../benchmarks/rules): the code the linter flags and its fix.",
        "On every push, CI proves three things about each pair, and none of them depends on the machine:",
        "",
        "- the linter reports that rule on `before`, and no other rule in the file;",
        "- it reports nothing on `after`;",
        "- both return the same, also for empty and one-element inputs.",
        "",
        f"The times are from one machine ({measured['machine']}). They give the scale and are not a CI gate.",
        "",
        "| Rule | Task | n | Before | After | Faster | Before, n doubled | After, n doubled | Faster at small n |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for result in sorted(results, key=lambda result: -result.full.before_seconds / result.full.after_seconds):
        small, half, full = result.small, result.half, result.full
        lines.append(
            f"| [`{result.rule}`](rules.md#{result.rule}) | {result.task} | {full.n:,} | {duration_label(full.before_seconds)} | {duration_label(full.after_seconds)} "
            f"| **{speedup_label(full.before_seconds / full.after_seconds)}** | {speedup_label(full.before_seconds / half.before_seconds)} | {speedup_label(full.after_seconds / half.after_seconds)} "
            f"| {speedup_label(small.before_seconds / small.after_seconds)} (n = {small.n}) |"
        )
    lines += [
        "",
        "How to read it:",
        "",
        "- **n doubled** compares n with n/2. About 2x is linear, about 4x is quadratic and hundreds is exponential: when `before` grows faster than `after`, the gap widens with the data.",
        "- **Faster at small n** below 1x means the fix is slower there. Leave the loop alone when the input is always that small.",
        "- Each pair isolates one pattern. Real code around it dilutes the gain: "
        "[merged fixes](real-world-optimizations.md) show what is left in practice.",
        "",
        "## Rules without a timing",
        "",
        *(f"- [`{rule}`](rules.md#{rule}): {reason}" for rule, reason in sorted(NOT_MEASURED.items())),
        "",
        "## Run it",
        "",
        "```bash",
        "uv run --python 3.13 --with numpy,scipy,pandas,numba python scripts/benchmark_rules.py",
        "python3 scripts/benchmark_rules.py --rule nested-loop   # one rule, prints and writes nothing",
        "```",
        "",
    ]
    return "\n".join(lines)


def machine() -> str:
    node = subprocess.run(["node", "--version"], check=True, capture_output=True, text=True).stdout.strip()
    go = subprocess.run(["go", "env", "GOVERSION"], check=True, capture_output=True, text=True).stdout.strip()
    return f"{platform.system()} {platform.machine()}, Python {platform.python_version()}, Node {node.lstrip('v')}, Go {go.removeprefix('go')}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure the before/after pair of every linter rule.")
    parser.add_argument("--rule", choices=sorted(pairs()), help="Measure one rule and print it.")
    args = parser.parse_args()
    results = []
    for rule, path in pairs().items():
        if args.rule in (None, rule):
            result = measure(rule, path)
            results.append(result)
            full = result.full
            print(f"{rule:<26}{duration_label(full.before_seconds):>10} -> {duration_label(full.after_seconds):>8}  {speedup_label(full.before_seconds / full.after_seconds)}", flush=True)
    if not args.rule:
        measured = {"machine": machine(), "results": [asdict(result) for result in results]}
        RESULTS.write_text(json.dumps(measured, indent=1) + "\n", encoding="utf-8")
        TARGET.write_text(render(measured), encoding="utf-8")


if __name__ == "__main__":
    main()
