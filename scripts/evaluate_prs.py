#!/usr/bin/env python3
"""Measure whether the linter flags the code that real, merged performance PRs changed.

For each PR in a list, scan the changed source files before and after the merge:

  flagged    a finding sits on a line the PR changed (within one line)
  explained  such a finding is also gone from that function after the PR: the stronger signal

Neither proves the finding names the PR's exact cause. `findings/KLOC` is the noise a reader pays for it.

The first run downloads the files with `gh` into the cache; later runs are offline.

Usage:
  python3 scripts/evaluate_prs.py                          # every list in benchmarks/
  python3 scripts/evaluate_prs.py --list benchmarks/prs-dev.json --details
  python3 scripts/evaluate_prs.py --scanner OTHER/analyze_complexity.py   # compare another version
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
SCANNER = ROOT / "skills" / "complexity-optimizer" / "scripts" / "analyze_complexity.py"
LISTS = [ROOT / "benchmarks" / f"prs-{name}.json" for name in ("own", "dev", "heldout")]
CACHE = Path.home() / ".cache" / "agent-complexity-optimizer" / "prs"
# Fixed here instead of read from the scanner, so two scanner versions are judged on the same PRs.
SOURCE_SUFFIXES = {
    ".py", ".pyx", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".java", ".go", ".rb", ".cs", ".rs", ".kt",
    ".scala", ".c", ".cc", ".cpp", ".h", ".hpp", ".sh",
}  # fmt: skip
NON_PRODUCT_RE = re.compile(r"(^|/)(tests?|__tests__|specs?|asv_bench|bench\w*|docs?|examples?|testing)/|(^|/)(test_|conftest)|[._-](test|spec)\.")
HUNK_RE = re.compile(r"@@ -(\d+)")
LINE_TOLERANCE = 1
DOWNLOADS_AT_ONCE = 8
SCANS_AT_ONCE = 4


@dataclass
class Outcome:
    pr: str
    title: str
    lines: int = 0
    findings: int = 0
    flagged: Counter = field(default_factory=Counter)
    explained: Counter = field(default_factory=Counter)
    skipped: str = ""


def github(path: str, *headers: str) -> bytes:
    flags = [part for header in headers for part in ("-H", header)]
    result = subprocess.run(["gh", "api", path, *flags], capture_output=True, timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace").strip()[:200])
    return result.stdout


def changed_lines(patch: str) -> list[int]:
    """Old-file line numbers the patch removes, or inserts next to."""
    lines, old = set(), 0
    for line in patch.splitlines():
        hunk = HUNK_RE.match(line)
        if hunk:
            old = int(hunk.group(1))
        elif line.startswith("+"):
            lines.add(old)
        elif line.startswith("-"):
            lines.add(old)
            old += 1
        elif not line.startswith("\\"):
            old += 1
    return sorted(lines)


def is_product_source(path: str) -> bool:
    parts = PurePosixPath(path)
    safe = not parts.is_absolute() and ".." not in parts.parts
    return safe and parts.suffix in SOURCE_SUFFIXES and not NON_PRODUCT_RE.search(path)


def download(repo: str, number: int, folder: Path) -> dict[str, list[int]]:
    """Fetch both versions of every changed source file; return the changed lines per file."""
    manifest = folder / "changed.json"
    if manifest.exists():
        return json.loads(manifest.read_text())
    pull = json.loads(github(f"repos/{repo}/pulls/{number}"))
    head = pull["head"]["sha"]
    base = json.loads(github(f"repos/{repo}/compare/{pull['base']['sha']}...{head}"))["merge_base_commit"]["sha"]
    files = json.loads(github(f"repos/{repo}/pulls/{number}/files?per_page=100"))
    changed = {
        f["filename"]: changed_lines(f["patch"])
        for f in files
        if f["status"] == "modified" and f.get("patch") and is_product_source(f["filename"])
    }
    for name in changed:
        for side, sha in (("before", base), ("after", head)):
            target = folder / side / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(github(f"repos/{repo}/contents/{name}?ref={sha}", "Accept: application/vnd.github.raw"))
    folder.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(changed))
    return changed


def scan(scanner: Path, folder: Path) -> dict:
    command = [sys.executable, str(scanner), str(folder), "--format", "json", "--max-findings", "1000000"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[-200:])
    return json.loads(result.stdout)


def per_function(report: dict) -> Counter:
    return Counter((f["path"], f["function"], f["kind"]) for f in report["findings"])


def judge(case: dict, scanner: Path) -> Outcome:
    outcome = Outcome(f"{case['repo']}#{case['number']}", case["title"])
    folder = CACHE / f"{case['repo'].replace('/', '__')}__{case['number']}"
    changed = download(case["repo"], case["number"], folder)
    if not changed:
        outcome.skipped = "no source file modified"
        return outcome
    before, after = scan(scanner, folder / "before"), scan(scanner, folder / "after")
    outcome.lines, outcome.findings = before["scanned_lines"], len(before["findings"])
    count_before, count_after = per_function(before), per_function(after)
    for f in before["findings"]:
        if any(abs(f["line"] - line) <= LINE_TOLERANCE for line in changed.get(f["path"], [])):
            outcome.flagged[f["kind"]] += 1
            key = (f["path"], f["function"], f["kind"])
            if count_after[key] < count_before[key]:
                outcome.explained[f["kind"]] += 1
    return outcome


def share(part: int, whole: int) -> str:
    return f"{part}/{whole} ({part / whole:.0%})" if whole else "—"


def summarize(name: str, outcomes: list[Outcome], details: bool) -> str:
    judged = [o for o in outcomes if not o.skipped]
    lines, findings = sum(o.lines for o in judged), sum(o.findings for o in judged)
    kinds = Counter(kind for o in judged for kind in o.flagged)
    explained = Counter(kind for o in judged for kind in o.explained)
    out = [
        f"## {name}",
        f"PRs judged {len(judged)} (skipped {len(outcomes) - len(judged)})",
        f"flagged    {share(sum(bool(o.flagged) for o in judged), len(judged))}",
        f"explained  {share(sum(bool(o.explained) for o in judged), len(judged))}",
        f"findings/KLOC {1000 * findings / max(lines, 1):.1f}  ({findings} in {lines:,} lines)",
        "",
        f"{'rule':<28}{'PRs flagged':>12}{'explained':>11}",
        *(f"{kind:<28}{count:>12}{explained[kind]:>11}" for kind, count in kinds.most_common()),
    ]
    if details:
        out.append("")
        for o in outcomes:
            verdict = "skip" if o.skipped else "EXPLAINED" if o.explained else "flagged" if o.flagged else "miss"
            out.append(f"{verdict:<10}{o.pr:<44}{o.title[:70]}  {','.join(o.explained or o.flagged)}")
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description="Does the linter flag the code that merged performance PRs changed?")
    parser.add_argument("--list", type=Path, action="append", help="JSON list of {repo, number, title}.")
    parser.add_argument("--scanner", type=Path, default=SCANNER)
    parser.add_argument("--details", action="store_true", help="Also print one line per PR.")
    args = parser.parse_args()
    for path in args.list or LISTS:
        cases = json.loads(path.read_text())
        with ThreadPoolExecutor(DOWNLOADS_AT_ONCE) as pool:

            def fetch(case: dict) -> str:
                try:
                    download(case["repo"], case["number"], CACHE / f"{case['repo'].replace('/', '__')}__{case['number']}")
                    return ""
                except (RuntimeError, subprocess.TimeoutExpired) as exc:
                    return f"{case['repo']}#{case['number']}: {exc}"

            failures = {case_error for case_error in pool.map(fetch, cases) if case_error}
        failed = {failure.split(":")[0] for failure in failures}
        with ThreadPoolExecutor(SCANS_AT_ONCE) as pool:
            ready = [case for case in cases if f"{case['repo']}#{case['number']}" not in failed]
            outcomes = list(pool.map(lambda case: judge(case, args.scanner.resolve()), ready))
        print(summarize(path.stem, outcomes, args.details))
        for failure in sorted(failures):
            print(f"not downloaded: {failure}", file=sys.stderr)
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
