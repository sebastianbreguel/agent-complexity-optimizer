"""Command line: pick files, scan them, rank the findings, print the report, set the exit code."""

import argparse
import os
import subprocess
from dataclasses import dataclass, field
from itertools import repeat
from pathlib import Path

from .baseline import mark_new, read_baseline, write_baseline
from .discovery import DEFAULT_EXCLUDES, changed_source_files, is_generated, is_test_path, list_source_files, read_text, without_inline_tests
from .findings import Finding
from .ranking import annotate, density, hotspots, rank
from .report import Report, render_json, render_lines, render_markdown
from .rules import RULES, SEVERITY_ORDER, render_rule, render_rule_list
from .scanners import scan_source

# Measured on 9 public repositories with 8 cores: with fewer files, the processes save a few ms and use
# three times the CPU; with more processes, the scan ends at about the same time.
MIN_FILES_TO_SPLIT = 500
MAX_PROCESSES = 6
FILES_PER_BATCH = 8


def parse_args(argv: list[str] | None) -> tuple[argparse.ArgumentParser, argparse.Namespace]:
    parser = argparse.ArgumentParser(description="Scan a repository for likely complexity hotspots, ranked by score.")
    parser.add_argument("root", nargs="?", default=".", help="Repository or directory to scan.")
    parser.add_argument("--format", choices=["markdown", "json", "lines"], default="markdown", help="lines: one `path:line` per finding, like a linter.")
    parser.add_argument("--exclude", action="append", default=[], help="Additional directory name to exclude.")
    parser.add_argument("--max-findings", type=int, default=50, help="Findings to list (hotspots and density use all of them).")
    parser.add_argument("--include-tests", action="store_true", help="Also scan test files (skipped by default).")
    parser.add_argument("--changed", metavar="BASE", help="Only scan files changed since the merge-base with BASE (e.g. main).")
    parser.add_argument(
        "--fail-on", choices=["high", "medium"], help="Exit 1 if a finding (a new one, with --baseline) has at least this severity."
    )
    parser.add_argument("--baseline", type=Path, metavar="FILE", help="Compare with a baseline written by --write-baseline.")
    parser.add_argument("--write-baseline", type=Path, metavar="FILE", help="Save all current findings as the baseline.")
    parser.add_argument("--rules", action="store_true", help="List every rule and exit.")
    parser.add_argument("--explain", choices=sorted(RULES), metavar="RULE", help="Print one rule: example, fix, what to check, and exit.")
    return parser, parser.parse_args(argv)


@dataclass
class ScanResult:
    findings: list[Finding] = field(default_factory=list)
    scanned_paths: set[str] = field(default_factory=set)
    scanned_lines: int = 0
    skipped_tests: int = 0
    generated_paths: list[str] = field(default_factory=list)


def scan_files(root: Path, paths: list[Path], include_tests: bool) -> ScanResult:
    result = ScanResult()
    for path in paths:
        relpath = path.relative_to(root).as_posix()
        if not include_tests and is_test_path(relpath):
            result.skipped_tests += 1
            continue
        text = read_text(path)
        if text is None:
            continue
        lines = text.splitlines()
        if path.suffix == ".rs" and not include_tests:
            lines = without_inline_tests(lines)
        if is_generated(path, lines):
            result.generated_paths.append(relpath)
            continue
        result.scanned_paths.add(relpath)
        result.scanned_lines += sum(1 for line in lines if line.strip())
        result.findings += annotate(scan_source(relpath, path.suffix, text, lines), lines)
    return result


def scan_in_processes(root: Path, paths: list[Path], include_tests: bool) -> ScanResult:
    """The result of `scan_files`, in the same order. Where processes cannot start, `scan_files` itself."""
    processes = min(MAX_PROCESSES, os.cpu_count() or 1)
    if processes == 1 or len(paths) < MIN_FILES_TO_SPLIT:
        return scan_files(root, paths, include_tests)
    import concurrent.futures  # 5 ms that a small scan does not need
    import multiprocessing

    batches = [paths[start : start + FILES_PER_BATCH] for start in range(0, len(paths), FILES_PER_BATCH)]
    result = ScanResult()
    running_before = set(multiprocessing.active_children())
    try:
        with concurrent.futures.ProcessPoolExecutor(processes) as pool:
            for batch in pool.map(scan_files, repeat(root), batches, repeat(include_tests)):
                result.findings += batch.findings
                result.scanned_paths |= batch.scanned_paths
                result.scanned_lines += batch.scanned_lines
                result.skipped_tests += batch.skipped_tests
                result.generated_paths += batch.generated_paths
    except (OSError, ImportError, RuntimeError):  # also what it raises when it cannot start a thread or a process dies
        # A process limit can stop the pool halfway. The processes that did start would keep this one from ending.
        for process in set(multiprocessing.active_children()) - running_before:
            process.terminate()
            process.join()
        return scan_files(root, paths, include_tests)
    return result


def main(argv: list[str] | None = None) -> int:
    parser, args = parse_args(argv)
    if args.rules or args.explain:
        print(render_rule(args.explain) if args.explain else render_rule_list())
        return 0
    root = Path(args.root).resolve()
    if not root.is_dir():
        parser.error(f"{args.root} is not a directory")
    excludes = DEFAULT_EXCLUDES | set(args.exclude)
    try:
        paths = changed_source_files(root, args.changed, excludes) if args.changed else list_source_files(root, excludes)
    except (subprocess.CalledProcessError, FileNotFoundError, IndexError) as exc:
        parser.error(f"--changed {args.changed}: {getattr(exc, 'stderr', '') or exc}".strip())

    scan = scan_in_processes(root, paths, args.include_tests)
    ranked = rank(scan.findings)
    try:
        diff = mark_new(ranked, read_baseline(args.baseline), scan.scanned_paths) if args.baseline else None
    except (OSError, ValueError, KeyError) as exc:
        parser.error(f"--baseline {args.baseline}: {exc}")
    if args.baseline:
        ranked.sort(key=lambda f: f.status == "known")  # new findings first, score order kept within each group
    if args.write_baseline:
        write_baseline(args.write_baseline, ranked)

    report = Report(
        scanned_files=len(scan.scanned_paths),
        scanned_lines=scan.scanned_lines,
        skipped={"tests": scan.skipped_tests, "generated": len(scan.generated_paths)},
        generated_files=scan.generated_paths,
        density=None if args.changed else density(ranked, scan.scanned_lines),
        total_findings=len(ranked),
        baseline=diff,
        hotspots=hotspots(ranked),
        findings=ranked[: args.max_findings],
    )
    render = {"json": render_json, "lines": render_lines, "markdown": render_markdown}[args.format]
    print(render(report).rstrip("\n"))

    if args.fail_on:
        gated = [f for f in ranked if f.status != "known"]
        if any(SEVERITY_ORDER[f.severity] <= SEVERITY_ORDER[args.fail_on] for f in gated):
            return 1
    return 0
